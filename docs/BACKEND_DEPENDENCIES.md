# 后端依赖安装与更新

已验证平台为 Windows x64、CPython 3.11。生产和开发运行使用 [requirements.txt](../backend/requirements.txt)，其中列出项目直接导入的运行依赖与 Argon2 extra，并自动加载 [requirements-lock.txt](../backend/requirements-lock.txt)。约束固定当前已验证的传递版本，只约束依赖解析实际需要的包。测试通过 [requirements-test.txt](../backend/requirements-test.txt) 额外安装 Starlette TestClient 使用的 httpx2。项目元数据中的版本范围用于描述兼容边界。

## 独立安装

在 `backend/` 使用独立虚拟环境。生产安装选择 `requirements.txt`，运行回归时选择 `requirements-test.txt`。

```powershell
$lifeosVerifyDir = Join-Path ([IO.Path]::GetTempPath()) ("lifeos-dependencies-" + [guid]::NewGuid())
python -m venv $lifeosVerifyDir
if ($LASTEXITCODE) { throw '创建隔离虚拟环境失败。' }
$lifeosVerifyPython = Join-Path $lifeosVerifyDir 'Scripts/python.exe'
& $lifeosVerifyPython -m pip install --only-binary=:all: -r requirements-test.txt
if ($LASTEXITCODE) { throw '依赖安装失败。' }
& $lifeosVerifyPython -m pip check
if ($LASTEXITCODE) { throw '依赖检查失败。' }
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTHONUTF8 = '1'
$env:LIFEOS_ENV = 'test'
& $lifeosVerifyPython -B tests/run_isolated.py
```

生产组合安装后通过 `pip check`，测试客户端未安装。加入测试依赖后再次通过 `pip check`，实际解析的 25 个包逐项与锁定版本一致。验证使用包索引提供的 wheel，部分文件来自本机缓存。该组合固定了版本，wheel 内容与来源仍由部署索引和平台决定。

## 安全公告与变更流程

2026-11-20 查询了上述 25 个项目运行和测试依赖的精确版本，PyPI 项目版本 JSON 与 OSV 批量查询均未返回命中公告。查询结果只反映当时数据库的收录情况。[PyPI JSON API](https://docs.pypi.org/api/json/) · [OSV API](https://google.github.io/osv.dev/post-v1-querybatch/)

新环境自带的 pip 24.0 和 setuptools 65.5.0 分别匹配到 12 条和 9 条 PyPI 公告。它们属于安装工具链。此次验收使用 wheel 安装，并保留现有工具链版本；正式构建应由部署方在独立构建环境验收受支持的 Python 与安装工具。其他操作系统、Python 版本和包索引需要重新验证。

更新时先查安全公告和上游兼容范围，选择最小必要版本变更。在新的隔离环境修改相应直接依赖或传递约束，安装两个组合并运行 `pip check`。用 `pip freeze` 与约束逐项对照，核对新增或消失的传递依赖。再查询候选版本的 PyPI／OSV 公告，运行完整隔离测试，记录变更原因、验证平台和已知风险。对工具链的大版本变更单独评估。
