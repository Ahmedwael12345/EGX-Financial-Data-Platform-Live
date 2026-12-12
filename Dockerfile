# syntax=docker/dockerfile:1
FROM python:3.11-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 egx \
    && useradd --uid 10001 --gid egx --create-home egx

FROM base AS loader
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-loader.txt .
RUN pip install --no-cache-dir -r requirements-loader.txt

ADD --checksum=sha256:4e92085d5d794cf949c50bb665b91384857cad58680c2d0bfc9c7ad353e98e85 https://repo.maven.apache.org/maven2/io/delta/delta-spark_2.12/3.3.2/delta-spark_2.12-3.3.2.jar /opt/jars/delta-spark.jar
ADD --checksum=sha256:c096975a2ca97ccc9b4005aa5cce16c9ac3903139d340da6665b66ace67d7c36 https://repo.maven.apache.org/maven2/io/delta/delta-storage/3.3.2/delta-storage-3.3.2.jar /opt/jars/delta-storage.jar
ADD --checksum=sha256:157963d60ae66d607e09466e8c0cdf8087e9cb20d0159899ffca96bca2528460 https://repo.maven.apache.org/maven2/org/postgresql/postgresql/42.7.7/postgresql-42.7.7.jar /opt/jars/postgresql.jar
RUN chmod a+r /opt/jars/*.jar \
    && install -d -o egx -g egx /app/data

ENV EGX_SPARK_JARS=/opt/jars/delta-spark.jar,/opt/jars/delta-storage.jar,/opt/jars/postgresql.jar \
    SPARK_LOCAL_IP=127.0.0.1 \
    PYSPARK_SUBMIT_ARGS="--master local[2] --driver-memory 1g --conf spark.sql.shuffle.partitions=8 pyspark-shell"
COPY src/ src/
COPY docker/load_data.py .
USER egx
ENTRYPOINT ["python", "load_data.py"]
CMD ["--if-empty"]

FROM base AS web
COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt
COPY app.py .
COPY templates/ templates/
COPY static/ static/
USER egx
EXPOSE 8000
CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=2", "--threads=2", "--access-logfile=-", "app:app"]
