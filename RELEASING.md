# 发布 `pylightcharts`（维护者手册）

一次完整发布 = 下面 8 步，全程约 15 分钟。`main`/`master` 上的
CI（`.github/workflows/ci.yml`）会替你校验其中的第 3、4、5、6 步。

> 只在**干净的工作区**发布：`git status` 除了本次要提交的内容外应当为空。

## 1. 版本号（三处必须一致）

| 文件 | 位置 |
| --- | --- |
| `pyproject.toml` | `version = "x.y.z"` |
| `pylightcharts/__init__.py` | 模块 docstring 里的 `- Version: x.y.z` |
| `pylightcharts/__init__.py` | `__version__` **和** `__version_info__` |

`tests/test_packaging.py::test_version_is_consistent` 会强制这三处一致：

```bash
python -m pytest tests/test_packaging.py -q
```

## 2. 写 changelog

`docs/changelog.md` 顶部加一节（Keep a Changelog 风格：`Added` /
`Changed` / `Fixed` / `Notes`，再补发布当天的日期）：

```markdown
## [0.2.2] - 2026-11-13
```

## 3. 重新构建 JS bundle（改了 `jslib/` 才需要）

```bash
# 也行：npm --prefix jslib run build  （PowerShell 5.1 不认 `&&` ✓）
cd jslib
node node_modules/rollup/dist/bin/rollup -c   # npx rollup -c 在本机可能卡住
node scripts/postbuild.mjs                    # 拷到 pylightcharts/js/
cd ..
```

产物必须**字节级**一致，否则 CI 的 `js` job 会红：

```bash
git diff --exit-code -- pylightcharts/js      # 提交后应当没有输出
```

## 4. 重新生成 API 文档

```bash
python scripts/gen_api_docs.py                # 更新 docs/api.md
```

CI 会重跑一遍并比对：`docs/api.md` 过期就报错。

## 5. 全量测试

```bash
python -m pytest tests -q                     # 应为 0 failed
```

需要 `minibt` / `miniqt` / `tutorials` 源码的测试会自动 skip，
所以 CI（只装本包）也能全绿。

## 6. 构建并检查产物

```bash
rm -rf dist build pylightcharts.egg-info
python -m build                               # wheel + sdist
```

* **wheel**：只装 `pylightcharts/` + `pylightcharts/js/{bundle,lightweight-charts}.js`
  + `index.html` + `styles.css` + `licenses/{LICENSE,NOTICE}`；不含 tests。
* **sdist**：完整源码树（`MANIFEST.in`：`examples/`、`scripts/`、`docs/`、
  `tests/`、`jslib/`、`requirements.txt`……），解压后可以直接
  `pytest tests -q` 跑通 —— 这样打包发行版/离线环境的人不用回仓库。
* 两个产物都不应包含 `minibt/`、`tutorials/`、`minibt_docs/`、`_diag_*.py`、
  `node_modules/` 或任何凭据 —— 用脚本检查（CI 也会跑）：

```bash
python scripts/check_sdist.py
```

真实设备复测后（WebView2 / QtWebEngine 客户端 + 服务端探针快照），检查性能基线：

```bash
python scripts/check_perf_baseline.py
```

任何红线失败返回 1；复测确认无退化可用 `--write` 刷新固定基线，
`--fail-on-regression` 可把「比旧基线变慢」也作为失败条件。

真实桌面复测建议走多次运行取中位数（至少 2 次全部通过红线才覆盖快照）：

```bash
python _ab_shell/run_client_probe_stable.py --runs 3 --min-pass 2 --refresh-baseline
```

产物校验和与发布附注（发布前 / CI 都会跑）：

```bash
python scripts/check_sdist.py                    # sdist + wheel 内容校验
python scripts/release_notes.py --dist dist --out dist/RELEASE_NOTES.md
python scripts/check_dist_fresh.py dist/pylightcharts-x.y.z.tar.gz
```

`release_notes.py` 会自动合并 `dist/RELEASE_<版本>.md` 里的 `## Highlights` 段落
（也可用 `--highlights` 指定文件）；缺失时只生成产物表。

### 可选：发版前真实桌面性能复测

如果本次改动涉及图表渲染 / 多格布局 / 指标层，建议发版前在桌面环境刷新稳态基线：

```bash
python _ab_shell/run_client_probe_stable.py --runs 3 --min-pass 2 --refresh-baseline
python scripts/check_perf_baseline.py --quiet
```

未满足「至少 2 次全部通过红线」时不会覆盖已有基线（返回 1）。

**打完之后再改资料 = sdist 过期**（`docs/changelog.md` / `README.md` /
`CHANGELOG` 都在 sdist 里）。收工前跑一次逐字节比对：

```bash
python scripts/check_dist_fresh.py dist/pylightcharts-x.y.z.tar.gz
```

它会把 sdist 里每个文件和工作区比一遍（`PKG-INFO` / `egg-info` 这类构建
生成物自动跳过）；报「内容已过期」就重新 `python -m build`。

```bash
# 干净环境装 wheel 再 import（CI 的 package job 也会做）
python -m venv /tmp/verify && /tmp/verify/bin/pip install dist/*.whl
/tmp/verify/bin/python -c "import pylightcharts; print(pylightcharts.__version__)"
```

## 7. 提交并打 tag

```bash
git add -A
git commit -m "Release 0.2.2"
git tag -a v0.2.2 -m "pylightcharts 0.2.2"
git push origin master --tags
```

## 8. 上传 PyPI

```bash
python -m pip install --upgrade twine
python -m twine check dist/*.whl dist/*.tar.gz
python -m twine upload dist/*.whl dist/*.tar.gz   # 需要 PyPI API token
```

发布附件（GitHub Release / 分发包）应包含：

- `dist/pylightcharts-x.y.z-py3-none-any.whl`
- `dist/pylightcharts-x.y.z.tar.gz`
- `dist/SHA256SUMS.txt`
- `dist/RELEASE_NOTES.md`（由 `scripts/release_notes.py` 生成）

建议直接使用一键准备脚本（打包 → 校验和 → 附注 → 校验）：

```bash
python scripts/prepare_release.py
# 只校验现有 dist：
python scripts/prepare_release.py --skip-build
# 额外运行 twine 校验 / gpg 签名 + 验签：
python scripts/prepare_release.py --twine-check --sign --verify-sign --gpg-key <key>
# 只检查版本一致性（CI package job 也会跑）：
python scripts/prepare_release.py --check-version --quiet
```

`prepare_release.py` 会检查 `pyproject.toml` 版本、`docs/changelog.md`
最新条目与 `dist` 产物文件名三者一致；`--twine-check` 运行
`python -m twine check`，`--sign` 用 gpg 为 `dist/SHA256SUMS.txt` 生成
`.asc` 签名，`--verify-sign` 再执行 `gpg --verify` 校验（需要本机安装 gpg）。

## 发布前最后确认（容易忘）

- 根目录的 `cci.py`、`example_realtime.py` 里有**真实天勤账号**，它们
  是**未跟踪**文件：不要 `git add -A` 时误加（`.gitignore` 也没忽略它们，
  提交前先 `git status` 看一眼）。
- `git add -A` 会不会带进 `_diag_*.py` / `_*.png`（已被 `.gitignore` 忽略，
  但新名字未必）？
- `pylightcharts/js/*` 是否已提交（`include-package-data` 靠它）。
- `README.md` 的「非 LWC 原生 API」清单、`README.zh-CN.md`、
  `docs/`、`docs/changelog.md` 四者描述是否一致。
- `python scripts/gen_api_docs.py` 生成的 `docs/api.md` 是否已提交
  （新增了公开方法却忘了重跑，CI 的 `docs` job 会红）。
