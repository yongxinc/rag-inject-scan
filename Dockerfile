# 基底政策（examples/vulnerable-rag/Dockerfile 相同）：Chainguard Python，以 digest 釘選。
# 建置階段取自 latest-dev 標籤，執行階段取自 latest；免費版只有這兩個，所以換 digest 時，
# Python 次版本可能跟著變，scripts/check-image-python.sh 會擋下未預期的變動。
# 確定要升級時，兩個 digest、該腳本的預期值、CI 測試版本與 README 要一起改。
FROM cgr.dev/chainguard/python@sha256:c0762e152bcd40a4e5320124fc00634cbaf170f9a76b52bde279801f0aad77cd AS build
USER root
WORKDIR /src
COPY requirements.lock requirements-build.lock ./
RUN python -m venv /build \
 && /build/bin/pip install --no-cache-dir --require-hashes --only-binary :all: -r requirements-build.lock \
 && python -m venv --without-pip /app \
 && /build/bin/pip --python /app/bin/python install --no-cache-dir --require-hashes --only-binary :all: -r requirements.lock
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN /build/bin/python -m hatchling build -t wheel -d /dist \
 && /build/bin/pip --python /app/bin/python install --no-cache-dir --no-deps --no-index /dist/*.whl

# 執行階段沒有 shell，也沒有 pip
FROM cgr.dev/chainguard/python@sha256:1dca1874f8172e0dcd241189a0677e59295b9615983dd29eed68a012d33d3613
COPY --from=build /app /app
WORKDIR /work
USER 10001:10001
ENTRYPOINT ["/app/bin/rag-inject-scan"]
