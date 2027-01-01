FROM apache/age:release_PG18_1.8.0@sha256:47a0b054c3663a3e64a25fc0c5a982f1b58348019274b326a691cdf77f78eb58 AS age-extension

FROM postgis/postgis:18-3.6@sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4

RUN rm /docker-entrypoint-initdb.d/10_postgis.sh

COPY --from=age-extension /usr/lib/postgresql/18/lib/age.so /usr/lib/postgresql/18/lib/
COPY --from=age-extension /usr/share/postgresql/18/extension/age.control /usr/share/postgresql/18/extension/
COPY --from=age-extension /usr/share/postgresql/18/extension/age--*.sql /usr/share/postgresql/18/extension/

CMD ["postgres", "-c", "shared_preload_libraries=age"]
