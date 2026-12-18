# 更新 lock 檔：改完 pyproject.toml 後執行 `make lock`
.PHONY: lock
EXPORT = uv export --quiet --frozen --no-emit-project --format requirements-txt

lock:
	uv lock
	$(EXPORT) --no-default-groups -o requirements.lock
	$(EXPORT) --only-group build -o requirements-build.lock
	$(EXPORT) --only-group dev -o requirements-dev.lock
