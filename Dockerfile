FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/vislam
COPY pyproject.toml ./
COPY vislam ./vislam
COPY tests ./tests
COPY scripts ./scripts
COPY examples ./examples
RUN pip install --no-cache-dir ".[test]"
EXPOSE 8080
ENTRYPOINT ["vislam"]
CMD ["serve", "--host", "0.0.0.0", "--workspace", "/data"]
