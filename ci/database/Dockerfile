FROM python:3.12-slim
RUN pip install --no-cache-dir pglast==6.17 \
    && mkdir /work \
    && chown 65534:65534 /work
COPY check_sql.py compare_schema.py /opt/studentledger/
USER 65534:65534
WORKDIR /work
ENTRYPOINT ["sh", "-ec", "tar -xf - && python /opt/studentledger/check_sql.py ."]
