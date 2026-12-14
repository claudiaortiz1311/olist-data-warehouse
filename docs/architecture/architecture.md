# Arquitectura de la Solución y Guía de Despliegue en AWS

## 1. Diagrama de Arquitectura End-to-End

```mermaid
flowchart LR
    subgraph Fuente["1. Fuente de Datos"]
        CSV["CSVs Olist (Kaggle) + Atributos Sinteticos (datasets/raw/*.csv)"]
    end

    subgraph ETL["2. Ingesta, Transformacion y BI as Code (Python + SQL)"]
        LOAD["scripts/load_oltp.py (psycopg2 COPY + FKs)"]
        BUILD["scripts/build_olap.py (CTAS + Indices + Reconciliacion)"]
        MBSETUP["scripts/setup_metabase.py (API REST + GeoJSON + 17 Cards)"]
    end

    subgraph Cloud["3. AWS EC2 (Amazon Linux 2023 - t3.small + 2 GB Swap)"]
        SG["AWS Security Group (SSH 22 Mi IP | Metabase 4000 | pgAdmin 5050 | PG 5433 Cerrado)"]
        subgraph Docker["Docker Compose (Red Interna)"]
            subgraph PG["PostgreSQL 16 (olist_dw)"]
                OLTP[("Schema: oltp (9 tablas - 1,55M filas)")]
                OLAP[("Schema: olap (2 hechos + 4 dimensiones)")]
            end
            PGA["pgAdmin 4 (Puerto 5050)"]
            MB["Metabase v0.64.9.3 (Puerto 4000 - Dashboard 4 Pestanas)"]
        end
    end

    CSV --> LOAD --> OLTP
    OLTP --> BUILD --> OLAP
    PGA --> PG
    OLAP --> MB
    MBSETUP --> MB
    SG --- Docker
```

---

## 2. Flujo de Ejecución Local

1. Configurar `.env` a partir de `.env.sample` con credenciales alfanuméricas seguras.
2. Colocar los 9 archivos CSV en `datasets/raw/` (excluidos de Git mediante `.gitignore`).
3. Levantar los contenedores de PostgreSQL 16, pgAdmin 4 y Metabase:
   ```bash
   docker compose up -d
   ```
4. Crear entorno virtual Python e instalar dependencias:
   ```bash
   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   # Linux / macOS:      source .venv/bin/activate
   pip install -r requirements.txt
   ```
5. Ejecutar la tubería automatizada de ingesta OLTP (que también inicializa el esquema `oltp` si no existe), construcción/validación OLAP y aprovisionamiento del Dashboard 2.0 en Metabase:
   ```bash
   python scripts/load_oltp.py
   python scripts/build_olap.py
   python scripts/setup_metabase.py
   ```

---

## 3. Guía Validada de Despliegue en AWS EC2 (Consigna 4)

Dado que los archivos CSV crudos (~127 MB) **no se commitean en Git** (siguiendo buenas prácticas de ingeniería de datos), la base validada localmente se exporta como un backup binario comprimido (`pg_dump -Fc`), se transfiere de forma segura a la instancia **AWS EC2** (vía `scp` o un bucket privado de **AWS S3**) y se restaura con `pg_restore`, para finalmente aprovisionar el dashboard de 17 visualizaciones con `scripts/setup_metabase.py`.

> **Nota de seguridad:** las credenciales reales, llaves `.pem`, archivos `.dump` y la IP pública productiva nunca se almacenan en el repositorio.

### Paso 1 — Crear la instancia AWS EC2 y el Security Group
- **AMI:** Amazon Linux 2023.
- **Tipo de instancia:** `t3.small` (2 GB de RAM, mínimo requerido por la JVM de Metabase).
- **Almacenamiento:** 20 GiB `gp3`.
- **Red:** VPC por defecto con **Auto-assign public IP: Enabled**.
- **Security Group (Inbound Rules):**
  - `SSH (22)` → **My IP** (administración segura).
  - `Custom TCP (4000)` → `0.0.0.0/0` (acceso HTTP a Metabase).
  - `Custom TCP (5050)` → `0.0.0.0/0` (acceso HTTP a pgAdmin, o restringido a IP propia).
  - **Importante:** **NO abrir el puerto `5433`**. PostgreSQL permanece aislado del exterior y solo es accesible dentro de la red interna de Docker (`postgres:5432`).

### Paso 2 — Instalar Git, Docker y Docker Compose en EC2
Conectarse mediante `ssh -i <tu-llave>.pem ec2-user@<IP_PUBLICA_EC2>` y ejecutar:
```bash
sudo dnf update -y
sudo dnf install git docker python3 -y
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user

sudo mkdir -p /usr/local/lib/docker/cli-plugins
sudo curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
```
Cerrar sesión SSH y volver a ingresar para aplicar el grupo `docker`.

### Paso 3 — Clonar el repositorio, configurar `.env`, agregar Swap y levantar contenedores
En una instancia de 2 GB de RAM conviven tres servicios (PostgreSQL, pgAdmin y Metabase), por lo que se habilita un archivo *swap* de 2 GB antes de iniciar el stack:
```bash
git clone https://github.com/claudiaortiz1311/olist-data-warehouse.git
cd olist-data-warehouse
cp .env.sample .env
nano .env   # Definir contraseñas largas, únicas y alfanuméricas

sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

docker compose up -d
docker ps
```

### Paso 4 — Exportar backup local y restaurar `olist_dw` en EC2
En la máquina **local** (evitando redirección `>` en PowerShell para no corromper el binario):
```bash
docker exec olist_postgres pg_dump -U olist_user -Fc -f /tmp/olist_dw.dump olist_dw
docker cp olist_postgres:/tmp/olist_dw.dump .
scp -i <tu-llave>.pem olist_dw.dump ec2-user@<IP_PUBLICA_EC2>:~/
```
*(Alternativa cloud: subir `olist_dw.dump` a un bucket privado de AWS S3 y descargarlo desde la EC2 mediante un IAM Role con permiso de lectura).*

En la instancia **EC2**, restaurar y verificar el conteo de órdenes (`99441`):
```bash
docker cp ~/olist_dw.dump olist_postgres:/tmp/olist_dw.dump
docker exec olist_postgres pg_restore -U olist_user -d olist_dw --no-owner /tmp/olist_dw.dump
docker exec olist_postgres psql -U olist_user -d olist_dw -c "SELECT COUNT(*) FROM olap.fact_orders;"
```

### Paso 5 — Aprovisionar el Dashboard 2.0 y usuario lector en Metabase
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install python-dotenv
python scripts/setup_metabase.py
```
- El script inicializa la cuenta administradora, conecta `Olist DW` restringida al schema `olap`, registra el mapa GeoJSON de los 27 estados de Brasil y construye las **17 visualizaciones** y el tablero de **4 pestañas** en `http://<IP_PUBLICA_EC2>:4000` (ingresar siempre con `http://`, no `https://`).
- Para compartir el acceso con evaluadores sin riesgo de edición accidental, desde **Admin settings > People** se crea un usuario de solo lectura dentro del grupo **All Users** con permiso **View** (no *Curate*) sobre la colección `Olist TP Final`.
