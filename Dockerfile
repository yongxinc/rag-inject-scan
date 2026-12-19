# 版本升級時，標籤與 digest 要一起換。
# 建置時要加 --platform linux/amd64：下方的安全修補目前只有 Alpine 的 x86_64 倉庫提供。
FROM python:3.13.18-alpine3.25@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e AS build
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

FROM python:3.13.18-alpine3.25@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e
# 基底映像尚未納入的 Alpine 安全修補（CVE-2026-124747、CVE-2026-119586）。
# 升級基底 digest 後，若已包含這些版本就可刪除這一段。
RUN apk add --no-cache \
      busybox=1.38.0-r13 busybox-binsh=1.38.0-r13 ssl_client=1.38.0-r13 sqlite-libs=3.54.1-r1
# 執行時不需要 pip，拿掉以減少攻擊面
RUN python -m pip uninstall --yes --root-user-action=ignore pip
COPY --from=build /app /app
WORKDIR /work
USER 10001:10001
ENTRYPOINT ["/app/bin/rag-inject-scan"]
