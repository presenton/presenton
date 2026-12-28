<p align="center">
  <img src="./readme_assets/images/logo.png" alt="Presenton" />
</p>

<p align="center">
  <a href="./README.md"><strong>English</strong></a> &middot;
  <strong>简体中文</strong> &middot;
  <a href="https://presenton.ai/download"><strong>快速开始</strong></a> &middot;
  <a href="https://presenton.ai/explore"><strong>模板</strong></a> &middot;
  <a href="https://docs.presenton.ai/"><strong>文档</strong></a> &middot;
  <a href="https://www.youtube.com/@presentonai"><strong>Youtube</strong></a> &middot;
  <a href="https://discord.gg/9ZsKKxudNE"><strong>Discord</strong></a>
</p>

<p align="center">
  <a href="https://github.com/presenton/presenton/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue?style=flat" alt="Apache2.0" /></a>
  <a href="https://github.com/presenton/presenton"><img src="https://img.shields.io/github/stars/presenton/presenton?style=flat" alt="Stars" /></a>
  <a href="https://presenton.ai/"><img src="https://img.shields.io/badge/Platform-Docker%20%7C%20Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat" alt="Platform" /></a>
</p>

<p align="center">
  <a href="https://trendshift.io/repositories/18582?utm_source=repository-badge&amp;utm_medium=badge&amp;utm_campaign=badge-repository-18582" target="_blank" rel="noopener noreferrer"><img src="https://trendshift.io/api/badge/repositories/18582" alt="presenton%2Fpresenton | Trendshift" width="250" height="55" /></a>
</p>

# 开源 AI 演示文稿生成器与 API（Gamma、Canva、Beautiful AI、Decktopus、Presentations AI 的开源替代）

> **本仓库是 [presenton/presenton](https://github.com/presenton/presenton) 的 fork**：在官方 `0.9.13-beta` 基础上提供 **简体中文界面**，并补充了 Windows 桌面安装包的构建与打包支持。
> Windows 预览版安装包：[`v0.9.13-beta-zh-win`](https://github.com/mamamii/presenton/releases/tag/v0.9.13-beta-zh-win) · Docker 镜像：`ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win`
> 本版本为非官方社区维护版本，与原项目开发团队无隶属关系，详见文末[免责声明](#免责声明)。

---

## 🆕 本轮修订说明（简体中文本地化 + Windows 桌面预览版）

本轮工作基于上游 `c048ae2d`（对应 `0.9.13-beta` 镜像），在分支 `feat/zh-cn-locale` 上完成，发布标签 `v0.9.13-beta-zh-win`。

### 提交清单

| 提交 | 说明 |
| --- | --- |
| `b1069641` fix(outlines): parse outline responses robustly and retry format once | 大纲响应支持裸 JSON / Markdown 围栏 / 前后夹带文字，解析失败重试一次 |
| `cefb749e` fix(outlines): support prompt-based JSON for custom providers | 自定义 LLM 端点的大纲生成改用 prompt-based JSON |
| `1814b271` fix(llm): support prompt-based structured JSON for custom providers | 幻灯片结构、内容生成与编辑在 `LLM=custom` 下改用 prompt-based JSON |
| `1ce521a4` feat(i18n): add Simplified Chinese interface translations | 新增 `zh` 界面语言（`servers/nextjs/messages/zh.json`，905 条文案），设置中可选「简体中文」，浏览器语言 `zh` / `zh-CN` / `zh-SG` / `zh-Hans-CN` 自动命中 |
| `e46bb645` feat(i18n): localize remaining pages, editors and settings dialogs | 仪表盘、大纲、演示文稿、模板编辑器、幻灯片编辑器工具栏、模型服务商设置、新手引导等页面里硬编码的文案全部接入 `next-intl`；`en/de/ar/zh` 四份语言包各 **1343 条**（新增 438 条）并逐键对齐 |
| `a22768af` feat(electron): localize desktop shell and default renderer to Chinese | 新增 `electron/app/utils/i18n.ts`、`electron/app/utils/menu.ts`；对话框、通知、更新提示、导出错误提示中文化；首次启动写入 `NEXT_LOCALE=zh` Cookie，使桌面端开箱即中文；系统语言既非中文也非英文时壳层兜底中文 |
| `15589080` build(electron): skip native module rebuild and allow a local Electron dist | `npmRebuild: false`（`sharp`、`@parcel/watcher` 均自带 N-API 预编译二进制，无需 node-gyp 重新编译）；新增 `PRESENTON_ELECTRON_DIST` 环境变量，可复用本地已下载的 Electron 压缩包，便于弱网/离线打包 |

### 行为说明

- **默认中文**：桌面端首次启动时，主进程向渲染进程写入 `NEXT_LOCALE=zh` Cookie。next-intl 的解析顺序是 Cookie → `Accept-Language` → 默认值，因此英文 Windows 上也会直接进入中文界面。
- **用户选择优先**：`seedRendererLocale()` 只在 Cookie 不存在时写入，用户在「设置 → 界面语言」中切换后不会被覆盖。
- **不改默认语言配置**：`servers/nextjs/i18n/config.ts` 的 `DEFAULT_LOCALE` 保持上游值，Web/Docker 部署行为不变。
- **仅影响界面文案**：演示文稿内容语言列表本就包含「中文（简体）」，后端与导出逻辑未改动。

### 测试

- `servers/nextjs/tests/interface-localization.test.mjs`：中文/德文键覆盖对齐、`zh` 语言协商、文案格式化（8 项全部通过）
- `electron`：`tsc --noEmit` 通过，`scripts/check-main-no-undef.cjs` 检查 45 个 Electron 主进程文件无未定义标识符

### Windows 预览版安装包

| 文件 | 大小 | SHA-256 | MD5 |
| --- | --- | --- | --- |
| `Presenton-0.9.13-beta.exe`（[下载](https://github.com/mamamii/presenton/releases/download/v0.9.13-beta-zh-win/Presenton-0.9.13-beta.exe)） | 789,170,587 字节 | `8891142270832cd9a19409f515e334c046b844a156c35fe217f2919572494037` | `4513b28fbcd5352e951fcbe78eabf5c2` |

打包流程（本地 Windows）：

```bash
cd electron
npm run build:nextjs            # 重新构建 Next.js standalone 产物（含中文语言包）
npm run build:electron          # 复制模板、生成版本信息、类型检查、编译、检查
PRESENTON_ELECTRON_DIST="<本地 electron-v42.x-win32-x64.zip>" node build.js
```

产物位于 `electron/dist/`：`Presenton-0.9.13-beta.exe`（NSIS 安装包）、`Presenton-0.9.13-beta.appx`（未签名，仅供 Store 提交）、`latest.yml` 与 `.blockmap`（自动更新元数据）。

> ⚠️ 安装包未做代码签名，Windows SmartScreen 会提示「未知发布者」，请选择「更多信息 → 仍要运行」。

### Docker 镜像（简体中文版）

上游 `.github/workflows/docker-release.yml` 把镜像名写死为 `ghcr.io/presenton/presenton`，fork 的 `GITHUB_TOKEN` 无法推送到官方命名空间（首次发布 `v0.9.13-beta-zh-win` 时该 workflow 正是在「Build and push multi-architecture image」这一步失败）。本轮改为跟随仓库所有者：`IMAGE_NAME: ghcr.io/${{ github.repository_owner }}/presenton`，镜像标签沿用 release 标签名。

| 项 | 值 |
| --- | --- |
| 镜像地址 | `ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win` |
| 构建来源 | 发布 release 时由 `.github/workflows/docker-release.yml` 构建并推送（`linux/amd64` + `linux/arm64`） |
| 手动触发 | Actions → **Docker Release** → Run workflow，产出 `ghcr.io/mamamii/presenton:dev` |
| 本地构建 | 见下方命令，无需任何 registry |

直接拉取运行：

```bash
docker run -it --name presenton -p 5001:80 \
  -v "./app_data:/app_data" \
  ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win
```

> 首次由 Actions 推送到 GHCR 的包默认是**私有**的。需要在 GitHub → 仓库 → Packages → `presenton` → Package settings 里改为 **Public**，否则别人 `docker pull` 会收到 `401 Unauthorized`。若暂时保持私有，请先执行 `docker login ghcr.io`。

本地自行构建（不需要 ghcr）：

```bash
git checkout feat/zh-cn-locale   # 含简体中文语言包
docker build -t presenton-zh:0.9.13-beta .
docker run -it --name presenton -p 5001:80 -v "./app_data:/app_data" presenton-zh:0.9.13-beta
```

自行推送到 GHCR（需要带 `write:packages` 权限的 PAT）：

```bash
echo "$GITHUB_TOKEN" | docker login ghcr.io -u <你的 GitHub 用户名> --password-stdin
docker buildx build --platform linux/amd64,linux/arm64 \
  -t ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win --push .
```

说明：

- 用 `docker compose up production` 时默认走 `docker-compose.yml` 里的 `build:`，在 `feat/zh-cn-locale` 分支上检出即为中文版；想用现成镜像，把 `build:` 段换成 `image: ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win`。
- Web/Docker 下无需额外配置：next-intl 按 `Accept-Language` 协商语言，中文浏览器自动进入中文界面；`NEXT_LOCALE=zh` 的 Cookie 种子只在桌面端首次启动时写入。
- 本文件中的 18 处 `docker run` 示例均已指向 `ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win`；英文 `README.md` 保持上游原文未改。
- `v0.9.13-beta-zh-win` 这个镜像标签要重新构建后才会出现：原发布标签指向的提交 `15589080` 中的 workflow 仍写死 `ghcr.io/presenton/presenton`，需要把标签移到含本次 CI 修改的提交后重新发布（或重新运行 Docker Release）；在那之前可先手动触发 `Docker Release`，产出 `ghcr.io/mamamii/presenton:dev`。

#### 重新构建以包含最新修订

镜像里的 Next.js 是 `Dockerfile` 的 `nextjs-builder` 阶段从源码现场构建的（`npm ci && npm run build`），本地 `.next` / `.next-build` 已被 `.dockerignore` 排除，所以**不需要、也无法**靠拷贝本地构建产物同步；只要让镜像基于含新提交的源码重新构建，改进就会自动进入镜像。

方式一：GitHub Actions（推荐，产出 `linux/amd64` + `linux/arm64` 多架构镜像）

1. 把分支推到 fork：`git push origin feat/zh-cn-locale`（先确认 `git log --oneline -3` 含 `5575ef93`、`814b5b01`、`0e7c3773`）。
2. GitHub → **Actions** → **Docker Release** → **Run workflow** → Branch 选 `feat/zh-cn-locale` → Run workflow。
3. 完成后拉取 `ghcr.io/mamamii/presenton:dev`（`workflow_dispatch` 触发的标签固定为 `dev`；只有发布 Release 时才会用 Release 标签，如 `v0.9.13-beta-zh-win`）。
4. 更新本地容器（`./app_data` 里的数据保留，旧 PPTX 需重新导出）：

```bash
docker pull ghcr.io/mamamii/presenton:dev
docker rm -f presenton
docker run -it --name presenton -p 5001:80 -v "./app_data:/app_data" ghcr.io/mamamii/presenton:dev
```

方式二：在任意装有 Docker 的机器上从源码构建（不经过 ghcr）

```bash
git fetch origin && git checkout feat/zh-cn-locale && git pull --ff-only
docker build -t presenton-zh:table-editable .
docker rm -f presenton
docker run -it --name presenton -p 5001:80 -v "./app_data:/app_data" presenton-zh:table-editable
```

`docker compose up production` 默认走 `docker-compose.yml` 里的 `build:`，同样会用当前检出的源码自动构建。

验证镜像内导出是否生效：

- 重启容器后重新导出那份 PPTX（旧文件不会自动更新），在 PowerPoint 里点一下表格文字，能直接编辑即为生效。
- 若表格仍是图片，先确认容器能访问字体来源（演示文稿 `fonts` 字段为 Google Fonts 链接时）：

```bash
docker exec -it presenton curl -sI "https://fonts.googleapis.com/css2?family=Roboto&display=swap" | head -n 1
```

  返回 `200` 才会加载到字体；若被网络拦截，请给容器配置代理（`-e HTTPS_PROXY=... -e HTTP_PROXY=...`），或把字体换成内置的本地 `/vendor/fonts/...` 字体后重新导出。

#### 在家用 NAS 上同步镜像

NAS 一般不适合在本机现场构建（Next.js 构建 + FastEmbed 模型预热，耗时长、占内存，部分 NAS 的 Docker 界面也不支持 BuildKit 缓存挂载），推荐由 GitHub Actions 构建、NAS 只负责拉取：

1. 先按上一节触发 **Docker Release**（分支选 `feat/zh-cn-locale`），产出 `ghcr.io/mamamii/presenton:dev`（同时含 `linux/amd64` 与 `linux/arm64`，x86 与 ARM NAS 都可用）。在 GitHub Actions 的 `Docker Release` 运行记录里确认最近一次运行是在分支 `feat/zh-cn-locale`、提交为 `2e6f764d`（或其后）且两个 job 均成功——本次修订包含提交 `2e6f764d`、`5575ef93`、`814b5b01`、`0e7c3773`；旧镜像（例如 2026-12-24 构建的 `dev`）不含这些改动。
2. 在 NAS 上查看当前在用的镜像，并在**拉取新镜像之前**先给它在本地打一个备份标签（`docker tag` 只能作用于本地已存在的镜像，所以这里不能直接写 `ghcr.io/mamamii/presenton:dev`，除非你已经 pull 过）：

```bash
docker images | grep -i presenton                          # 看本地有哪些 presenton 镜像
docker ps --format '{{.Names}}\t{{.Image}}' | grep -i presenton   # 看正在运行的容器用的是哪个镜像
docker tag <上面看到的当前镜像:标签> presenton:backup-$(date +%Y%m%d)
```

3. 拉取新镜像并重建容器，**保留原来的 `/app_data` 挂载**（`fastapi.db`、已生成的演示文稿、导出文件、字体、模板都在里面，不会随容器重建丢失）：
   - Compose（群晖 Container Manager 的「项目」、威联通 Container Station、Unraid Compose 插件、TrueNAS 均可用）：把 `docker-compose.yml` 里 `production` 服务的 `build:` 两行换成 `image: ghcr.io/mamamii/presenton:dev`；若 NAS 是 ARM 架构，另把 `platform:` 改为 `linux/arm64`（或删掉该行），然后：

```bash
docker pull ghcr.io/mamamii/presenton:dev
docker compose pull production && docker compose up -d production
```

   - 纯网页操作：在「映像/Registry」里拉取 `ghcr.io/mamamii/presenton:dev`，编辑原容器把镜像标签改为该值（或删除容器后用原挂载路径、`5001:80` 端口、原环境变量重新创建）。
   - 若 GHCR 包是私有的：先在 NAS 上 `docker login ghcr.io -u <用户名> -p <带 read:packages 权限的 PAT>`，或在 NAS 的镜像仓库/Registry 设置里填同样的账号密码。
   - 国内网络拉取慢时可用南京大学镜像站（同一镜像、匿名可用）：`docker pull ghcr.nju.edu.cn/mamamii/presenton:dev`，之后 `docker tag ghcr.nju.edu.cn/mamamii/presenton:dev ghcr.io/mamamii/presenton:dev` 统一名字即可；镜像站可能缓存旧构建，用 `docker image inspect ... --format '{{.Created}}'` 核对时间。
   - 拉完可核对新镜像的创建时间是否就是刚才 CI 的运行时间：`docker image inspect ghcr.io/mamamii/presenton:dev --format '{{.Created}}'`。
   - 用 `docker run` 起的容器（非 Compose）：按旧容器自动生成新容器的启动参数，并保留旧容器便于回滚：

```bash
# 生成启动参数（只读，不做任何改动；docker inspect 的 .Name 带前导斜杠，用 slice 去掉）
docker inspect presenton --format '{{range .Config.Env}}-e {{printf "%q" .}} {{end}}{{range $p, $b := .HostConfig.PortBindings}}{{range $b}}-p {{if .HostIp}}{{.HostIp}}:{{end}}{{.HostPort}}:{{$p}} {{end}}{{end}}{{range .Mounts}}{{if eq .Type "bind"}}{{if .RW}}-v {{printf "%q" (printf "%s:%s" .Source .Destination)}} {{else}}-v {{printf "%q" (printf "%s:%s:ro" .Source .Destination)}} {{end}}{{else if eq .Type "volume"}}-v {{printf "%q" (printf "%s:%s" .Name .Destination)}} {{end}}{{end}}{{if and .HostConfig.RestartPolicy.Name (ne .HostConfig.RestartPolicy.Name "no")}}--restart {{.HostConfig.RestartPolicy.Name}} {{end}}--name {{slice .Name 1}}' > /tmp/presenton-args.txt

docker stop presenton && docker rename presenton presenton-old
# 必须用 eval：$(cat ...) 不会重新解析参数里的双引号，-v "/path:/app_data" 会被当成卷名而报 invalid characters
eval "docker run -d $(cat /tmp/presenton-args.txt) ghcr.io/mamamii/presenton:dev"
docker ps --filter name=presenton && docker logs --tail 40 presenton
```

   确认新容器正常后 `docker rm presenton-old`；出问题时 `docker rm -f presenton && docker rename presenton-old presenton && docker start presenton` 回滚。
4. 验证：容器重启后**重新导出**那份 PPTX（旧文件不会更新），在 PowerPoint 里能直接编辑表格单元格文字即生效。若仍是图片，在 NAS 上检查容器能否访问 Google Fonts：

```bash
docker exec -it presenton curl -sI "https://fonts.googleapis.com/css2?family=Roboto&display=swap" | head -n 1
```

   返回 `200` 才正常；家庭网络访问不了时给容器加代理（`-e HTTPS_PROXY=... -e HTTP_PROXY=...`），或改用内置的本地 `/vendor/fonts/...` 字体后重新导出。
   - **若更新后界面变回英文、表格又变回图片**：说明拉到的 `dev` 是从 `main` 构建的——`main` 不含简体中文语言包和表格导出改写（`servers/nextjs/messages/zh.json`、`i18n/config.ts` 的 `zh` 项、`lib/smart-slide-export-html.ts` 都只在 `feat/zh-cn-locale` 上）。到 Actions 里看那次 `Docker Release` 运行的 Branch 是否为 `feat/zh-cn-locale`，不是就重新触发；拉完先在 NAS 上验证镜像内容再重建容器：
     ```bash
     docker run --rm --entrypoint sh ghcr.nju.edu.cn/mamamii/presenton:dev -c 'grep -rl "简体中文" /app/servers/nextjs/.next-build | head -n 2; grep -rl "\"tr\",\"colgroup\",\"col\"" /app/servers/nextjs/.next-build | head -n 2'
     ```
     两条命令都应有 js 文件路径输出；若没有输出，就是构建分支不对（或镜像站缓存了旧构建，`docker image inspect ... --format '{{.Created}}'` 核对时间）。
5. 回滚：把 Compose 的 `image:` 指回第 2 步 `docker tag` 留存的 `presenton:backup-YYYYMMDD` 后 `docker compose up -d production`。

### 后续修订：PPTX 表格导出为可编辑文本

在 `feat/zh-cn-locale` 分支上继续修订（不随 `v0.9.13-beta-zh-win` 发布标签，需重新构建镜像/安装包后才生效）。

| 提交 | 说明 |
| --- | --- |
| `0e7c3773` checkpoint: before editable table export rewrite (includes table layout fix) | 改写前的回滚点（含表格布局修复），同时打了标签 `checkpoint/pre-editable-table-export` |
| `814b5b01` feat(export): rewrite tables with colgroup widths and section styles into div table markup | 导出前把 `<table>` 改写为等价的 `<div>` 表格结构，列宽与分节样式一并迁移 |
| `5575ef93` test(export): cover colgroup widths, section style merging and new bail-out cases | 新增 3 个用例 + 15 个「保持原样」拒绝场景 |

**问题**：智能幻灯片（Smart Slide）里的 `<table>` 在导出的 PPTX 中是一整张位图，文字无法编辑。

**原因**：`@presenton/export-core` 在导出时会强制低质量并把 `<table>` 元素整体截图；另外当字体不可用（`font.unavailable`）时，任何文字元素也会被逐个截图。

**做法**：`servers/nextjs/lib/smart-slide-export-html.ts` 的 `normalizeSmartSlideHtmlForExport()` 在导出页渲染前把满足条件的 `<table>` 改写成语义等价的 `<div>` 表格（`display:table` / `table-row` / `table-cell`）。`<colgroup>`/`<col>` 的列宽会下传到对应单元格（单元格自带 `width` / `w-*` 时以单元格为准）；`<thead>`/`<tbody>`/`<tfoot>` 上的 `class`/`style`/`align`/`bgcolor`/`valign` 合并到行与单元格。凡是无法确定语义的情况（`colspan`/`rowspan`、嵌套表格、`divide-*` 等依赖表格子选择器的工具类、列数不一致、未知属性、`colgroup` 带属性或出现在行之后等）一律放弃改写，保持旧行为。

**结果**：每个单元格的文字成为 PPTX 中的原生文本形状（`<p:sp>` + `<a:t>`），可直接改字、改字体、改颜色。**注意**：它是一组原生形状（每行一个底色矩形 + 每格一个文本框），**不是** PowerPoint 原生表格对象，因此没有合并单元格/行列自动重排能力。

**字体前提**：导出页必须能加载演示文稿 `fonts` 字段里声明的字体——仓库自带的 Roboto/Anton 等通过 `/vendor/fonts/...` 本地提供，Google Fonts 则通过 `fonts.googleapis.com` 加载。若字体加载失败，export-core 会把文字（包括每个单元格）单独截图，导出结果看起来仍是图片；这属于 export-core 的既有行为，与表格改写无关。Docker 容器内导出时同样需要能访问这些字体来源。

**验证**：

- `cd servers/nextjs && node --test tests/smart-slide-export-html.test.mjs` → 11/11 通过（注意该测试依赖当前目录下的 `tsconfig.json` 与 `lib/`，必须在 `servers/nextjs` 下运行）。
- 在 Chromium 中用项目实际构建的 CSS + Tailwind 运行时对比改写前后的表格：容器与行的矩形完全一致，25 个单元格的计算样式（`text-align`/`font-weight`/`color`/`background`/`padding`/`font-size`/`vertical-align`/`border-bottom`）0 处差异。
- 整页导出（含 Roboto/Anton 字体）后检查 `ppt/slides/slide1.xml`：25 个单元格全部为 `<p:sp>` + `<a:t>`，不再出现 `Presenton Native Image N`。

**回滚**：`git checkout checkpoint/pre-editable-table-export`，或 `git revert 5575ef93 814b5b01`（桌面端回滚后还需从备份目录 `E:\presenton-checkpoints\nextjs-pre-editable-table-export` 恢复 `electron/resources/nextjs` 与 `electron/dist/win-unpacked/resources/app.asar.unpacked/resources/nextjs` 并重新构建）。

**同步到 Docker 镜像**：`Dockerfile` 的 `nextjs-builder` 阶段直接从源码执行 `npm ci && npm run build`（`.dockerignore` 已排除本地的 `.next`/`.next-build`），因此只要镜像基于包含上述提交的源码重新构建，改进就会自动进入镜像，无需手动拷贝构建产物。具体步骤见上方「Docker 镜像（简体中文版）→ 重新构建以包含最新修订」。

### 后续修订：导出文件名保留中文标题

**问题**：中文标题的演示文稿导出后，下载的文件名变成 `-_f19ce633-....pptx` 这类「横线 + UUID」的名字，界面里设定的标题丢失。

**原因**：两层原因叠加——

1. 导出运行时 `@presenton/export-core`（`presentation-export/node_modules/@presenton/export-core/dist/index.js`）自带的 `sanitizeFilename` 只保留 `[a-zA-Z0-9-]`，中文标题被清空后只剩分隔符，于是保存为 `-_<uuid>.pptx`。
2. 浏览器下载时，服务端响应头 `Content-Disposition` 的优先级高于 `<a download="...">` 属性，而 `/api/export-presentation/file` 之前用的就是导出运行时落盘的文件名，所以前端 `buildSafeExportFileName()` 算好的中文名被覆盖了。

**做法**：

- `servers/nextjs/app/api/export-presentation/route.ts`：导出完成后，在返回的下载地址上附带 `download` 查询参数（由 `buildSafeExportFileName(title, format)` 生成，例如 `季度报告-Q1.pptx`）。
- `servers/nextjs/app/api/export-presentation/file/route.ts`：读取 `download` 参数并做校验（长度 ≤ 120、禁止 `/`、`\`、控制字符与 `.`/`..`、扩展名必须是 `.pdf`/`.pptx`），合法时用作 `Content-Disposition` 的文件名（`filename*` 按 RFC 5987 编码），否则回退到落盘文件名。存储路径与权限校验逻辑不变。
- `servers/nextjs/tests/export-download-name.test.mjs`：新增 4 个用例，覆盖中文标题、ASCII 标题、非法 `download` 参数回退以及路径校验不受影响。

**验证**：`cd servers/nextjs && node --test tests/export-download-name.test.mjs tests/export-file-name.test.mjs` → 9/9 通过。

### 已知问题

- 页面 `<head>` 的 title/description 等 metadata 仍为英文（不影响界面显示）。
- 自动更新通道仍指向官方 `presenton/presenton` 仓库。
- 桌面端未包含对外 REST API / MCP 服务（与上游一致，`PRESENTON_ELECTRON=true` 时关闭）。
- 表格导出的是一组原生形状而非 PowerPoint 原生表格对象：单元格文字可编辑，但不能像表格那样自动重排/合并单元格；`colspan`/`rowspan`、嵌套表格等复杂表格仍会保持旧的截图行为。
- 导出页字体加载失败时（例如容器无法访问 `fonts.googleapis.com`），文字会被 export-core 逐个截成图片；此时请检查网络/代理或改用内置本地字体。

---

发现 Presenton 能做什么：从 AI 驱动的演示文稿生成，到编辑、导出，以及灵活多样的模型服务商。

[▶ 观看 Presenton 演示](https://github.com/user-attachments/assets/93e541dc-8487-4dcf-a9a0-95ad5ca94453)

### ✨ 为什么选择 Presenton

无 SaaS 锁定 · 无强制订阅 · 完全掌控模型与数据

Presenton 有什么不同？

- 通过 [Docker 镜像](https://docs.presenton.ai/v3/get-started/quickstart) 在 Web 上**完全自托管**
- 或下载[桌面应用](https://presenton.ai/download)（Mac、Windows、Linux）
- 支持 Ollama、LM Studio、OpenAI、Gemini、Vertex AI、Azure OpenAI、Amazon Bedrock、Fireworks、Together AI、Anthropic，以及任何 OpenAI 兼容的服务商
- 自带 AI 演示文稿生成 API
- 完全开源（Apache 2.0）
- 可使用自己的设计/模板
- **可完整编辑的 PPTX 导出**

> [!TIP]
> **给我们点个星！** 一个 ⭐ 代表你的支持，也鼓励我们持续打磨！😇

<p align="center">
  <img src="./readme_assets/images/banner_bg.gif" alt="Presenton" />
</p>

#

### 🎛 功能特性

用一段提示词、上传的文档，或你自己的 PowerPoint 设计稿来创建演示文稿。挑选内置模板、填入你惯用的 AI 服务商与 API Key，用拖拽式编辑器手工打磨，最后导出可完整编辑的演示文稿。

<p align="center">
  <img src="./readme_assets/images/drag-and-edit.gif" alt="Presenton 幻灯片编辑器中的拖拽编辑" />
</p>

<p align="center">
  <img src="./readme_assets/images/features.png" alt="Presenton 特性：自定义设计、AI 生成、自带 API Key、内置模板" />
</p>

<p align="center">
  <img src="./readme_assets/images/chatgpt-2-1.png" alt="使用现有 ChatGPT 订阅创建演示文稿：安全私密、即开即用、无需 API Key" />
</p>

#

### 🎨 内置的 PowerPoint AI 演示模板

浏览内置的 AI 演示模板，覆盖融资路演、商业报告、高管汇报、教学课件等场景。预览每一页可编辑的版式，选定风格，再用 Presenton 从提示词或文档生成可完整编辑的 PowerPoint（`.pptx`）或 PDF 演示文稿。

要定制内置设计，打开它的预览并选择 **复制为自定义**（Copy to custom）。
副本会出现在 **自定义** 模板中，沿用现有的模板编辑器。

<table border="1" cellpadding="16" cellspacing="0" width="100%">
<tr>
<td align="center" width="33%">
  <a href="https://presenton.ai/explore/momentum">
    <img src="./readme_assets/templates/Momentum.png" alt="Momentum AI 演示模板：销售报告、KPI、图表与高管摘要版式" />
  </a>
  <br />
  <sub>
    <b>Momentum 商务演示模板</b> — 销售报告、战略汇报与数据叙事
    <br />
    <a href="https://presenton.ai/explore/momentum">预览 Momentum 商务模板 ↗</a>
  </sub>
</td>
<td align="center" width="33%">
  <a href="https://presenton.ai/explore/dynamic">
    <img src="./readme_assets/templates/Dynamic.png" alt="Dynamic AI 演示模板：高对比度的创意与视觉叙事版式" />
  </a>
  <br />
  <sub>
    <b>Dynamic 创意演示模板</b> — 方案提案、视觉故事与高冲击力汇报
    <br />
    <a href="https://presenton.ai/explore/dynamic">预览 Dynamic 演示模板 ↗</a>
  </sub>
</td>
<td align="center" width="33%">
  <a href="https://presenton.ai/explore/executive">
    <img src="./readme_assets/templates/Executive.png" alt="Executive PowerPoint 模板：领导力、战略与决策类版式" />
  </a>
  <br />
  <sub>
    <b>Executive PowerPoint 模板</b> — 领导层汇报、战略规划与决策型报告
    <br />
    <a href="https://presenton.ai/explore/executive">预览 Executive PowerPoint 模板 ↗</a>
  </sub>
</td>
</tr>
<tr>
<td align="center" width="33%">
  <a href="https://presenton.ai/explore/general">
    <img src="./readme_assets/templates/General.png" alt="General 演示模板：适配商务与教学的通用版式" />
  </a>
  <br />
  <sub>
    <b>General 通用演示模板</b> — 适用于商务、教育与日常主题的灵活版式
    <br />
    <a href="https://presenton.ai/explore/general">预览 General 演示模板 ↗</a>
  </sub>
</td>
<td align="center" width="33%">
  <a href="https://presenton.ai/explore/modern">
    <img src="./readme_assets/templates/Modern.png" alt="Modern 路演模板：面向产品、创业与作品集的现代版式" />
  </a>
  <br />
  <sub>
    <b>Modern 路演模板</b> — 适用于初创、产品与作品集的现代风格
    <br />
    <a href="https://presenton.ai/explore/modern">预览 Modern 路演模板 ↗</a>
  </sub>
</td>
<td align="center" width="33%">
  <a href="https://presenton.ai/explore/standard">
    <img src="./readme_assets/templates/Standard.png" alt="Standard 商务演示模板：报告、提案与公司介绍版式" />
  </a>
  <br />
  <sub>
    <b>Standard 商务演示模板</b> — 专业报告、提案与公司介绍
    <br />
    <a href="https://presenton.ai/explore/standard">预览 Standard 商务模板 ↗</a>
  </sub>
</td>
</tr>
</table>

<p align="center">
  <a href="https://presenton.ai/explore"><strong>浏览全部免费 AI 演示模板 →</strong></a>
  &nbsp;&middot;&nbsp;
  <a href="https://presenton.ai/custom-template"><strong>从你的 PPTX 生成 AI 可用的 PowerPoint 模板 →</strong></a>
</p>

#

### 💻 Presenton 桌面版

用你自己的模型服务商（BYOK）创建 AI 演示文稿，或把一切都在本机运行，完全掌控数据隐私。

<p align="center">
  <a href="https://presenton.ai/download">
    <img src="./readme_assets/images/banner.png" alt="桌面版下载" />
  </a>
</p>

**支持的平台**

<table>
<tr>
<th align="left">平台</th>
<th align="left">架构</th>
<th align="left">安装包</th>
<th align="left">下载</th>
</tr>

<tr>
<td><b>macOS</b></td>
<td>Apple Silicon / Intel</td>
<td><code>.dmg</code></td>
<td><a href="https://presenton.ai/download">下载 ↗</a></td>
</tr>

<tr>
<td><b>Windows</b></td>
<td>x64</td>
<td><code>.exe</code></td>
<td><a href="https://github.com/mamamii/presenton/releases/tag/v0.9.13-beta-zh-win">下载简体中文预览版 ↗</a></td>
</tr>

<tr>
<td><b>Linux</b></td>
<td>x64</td>
<td> <code>.deb</code></td>
<td><a href="https://presenton.ai/download">下载 ↗</a></td>
</tr>

</table>

**部署到云服务商**

<div style="display:flex; gap:12px; align-items:center;">
  <a href="https://railway.com/deploy/presenton-ai-presentations">
    <img
      src="https://railway.com/button.svg"
      alt="Deploy on Railway"
      style="height:38px;"
    />
  </a>
  <a href="https://cloud.digitalocean.com/apps/new?repo=https://github.com/presenton/presenton/tree/main">
    <img
      src="https://www.deploytodo.com/do-btn-blue.svg"
      alt="Deploy to DigitalOcean"
      style="height:36px;"
    />
  </a>
</div>

#

Presenton 让你完全掌控自己的 AI 演示工作流：自选模型、自定义体验、数据保持私密。

- **自定义模板与主题** — 用 HTML 和 Tailwind CSS 创建无限量的演示设计
- **AI 模板生成** — 从已有的 PowerPoint 文档生成演示模板
- **灵活的生成方式** — 用提示词或上传的文档构建演示文稿
- **导出即用** — 保存为 PowerPoint（PPTX）与 PDF，排版专业
- **内置 MCP 服务** — 通过 Model Context Protocol 生成演示文稿
- **自带 API Key** — 使用你自己的 OpenAI、Google Gemini、Vertex AI、Azure OpenAI、Anthropic Claude 或任何兼容服务商的 Key，用多少付多少，没有隐藏费用与订阅
- **集成 Ollama** — 本地运行开源模型，隐私无忧
- **兼容 OpenAI API** — 可连接任意 OpenAI 兼容端点并使用你自己的模型
- **多服务商支持** — 文本与图像生成服务商可自由混搭
- **多样的图像生成** — 可选 GPT Image 2、Gemini Flash、Pexels 或 Pixabay
- **丰富的媒体支持** — 图标、图表与自定义图形，做出专业的演示
- **本地运行** — 所有处理都在你的设备上完成，不依赖云端
- **API 部署** — 作为你自己的 API 服务托管给团队使用
- **多用户工作区** — 每个用户拥有独立工作区，可在内置管理后台管理账号
- **完全开源** — Apache 2.0 许可，可查看、修改并参与贡献
- **Docker 就绪** — 一条命令部署，本地模型可用 GPU 加速
- **Electron 桌面应用** — 在 Windows、macOS、Linux 上以原生桌面应用运行（无需浏览器）
- **使用 ChatGPT 账号登录** — 用免费或付费的 ChatGPT 账号登录即可开始生成，无需另外申请 API Key

#

### ☁️ Presenton Cloud

直接在浏览器中运行 Presenton——无需安装、无需配置，随时随地开始创建演示文稿。

<p align="center">
  <a href="https://presenton.ai">
    <img src="./readme_assets/images/cloud-banner.png" alt="Presenton Cloud" />
  </a>
</p>

#

### 🏢 Presenton Enterprise

用版本化的 Helm Chart 在 Kubernetes 上部署与管理整个组织的 Presenton，提供详细的审计日志与集中式管理控制台。企业级认证支持 SSO，并通过 OAuth、OIDC 与 SCIM 自动完成用户开通。

<p align="center">
  <a href="https://presenton.ai/enterprise">
    <img src="./readme_assets/images/readme_Enterprise.png" alt="Presenton Enterprise 特性：Helm Chart 部署、审计日志、集中管理、企业 SSO 与用户开通" />
  </a>
</p>

#

### ⚡ 运行 Presenton

  <p>
    Presenton 有两种运行方式：用 <strong>Docker</strong> 一条命令跑起来，无需在本地安装开发环境；或者用 <strong>Electron 桌面应用</strong>获得原生应用体验（适合开发或离线使用）。
  </p>

**方式一：Electron（桌面应用）**

   <p>
    把 Presenton 作为原生桌面应用运行。LLM 与图像服务商（API Key 等）可在应用内配置。随应用打包的后端同样适用 Docker 中的那些环境变量。
  </p>

  <p>
    <strong>前置条件：</strong>Node.js（LTS）、npm、Python 3.11，以及
    <a href="https://docs.astral.sh/uv/">uv</a>
    （用于 <code>servers/fastapi</code> 中共享的 FastAPI 后端）。
  </p>

- 首次初始化
  <pre><code class="language-bash">cd electron
  npm run setup:env</code></pre>

  该命令会安装 Node 依赖、在 FastAPI 服务中执行 <code>uv sync</code>，并安装 Next.js 依赖。

- 以开发模式运行
  <pre><code class="language-bash">npm run dev</code></pre>
  <p>
  该命令会编译 TypeScript 并启动 Electron，后端与界面都在桌面窗口内本地运行。
  </p>

- 构建可分发包（可选）
  生成 Windows、macOS 或 Linux 的安装程序：
  <pre><code class="language-bash">npm run build:all
  npm run dist</code></pre>
  <p>
  输出文件写入 <code>electron/dist</code>（或你在 <code>electron-builder</code> 配置中指定的位置）。
  </p>
  <p>
  如需在 Mac App Store 之外发布 macOS DMG，请先按
  <code>docs/macos/dev/direct-distribution.md</code> 完成一次性的 Developer ID 与公证配置，然后在 <code>electron/</code> 目录下执行
  <code>APPLE_KEYCHAIN_PROFILE="presenton-notary" npm run build:all:mac:signed</code>。
  </p>

**方式二：Docker**

- 启动 Presenton
  Linux/MacOS（Bash/Zsh）：
  <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

  Windows（PowerShell）：
  <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -v "${PWD}\app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 打开 Presenton
  <p>
  在任意浏览器中访问 <a href="http://localhost:5001">http://localhost:5001</a> 即可使用。
  </p>

  <blockquote>
  <p>
    <strong>提示：</strong>把 <code>5001</code> 换成任意端口即可让 Presenton 运行在其他端口上。使用 Docker Compose 时，可设置
    <code>PRESENTON_HTTP_HOST_PORT</code>，例如
    <code>PRESENTON_HTTP_HOST_PORT=8080 docker compose up production</code>。
  </p>
  </blockquote>

#

### ⚙️ 部署配置

下表与本仓库 **`docker-compose.yml`** 中转发的环境变量一致（`production`、`production-gpu`、`development`、`development-gpu`）。把取值写进 compose 文件同目录的 `.env`，或在 `docker compose up` 前导出它们。Electron 应用的后端在 Docker 之外运行时也能读取同名变量。

代码中还存在其他可选变量（例如高级 Mem0 路径、LiteParse 运行器，以及 Next.js 与 FastAPI 不同源时的 `FAST_API_INTERNAL_URL`），它们**没有**接入 `docker-compose.yml`。支持的变量名可在 `servers/fastapi/utils/get_env.py` 与 `servers/nextjs/` 下的服务端工具函数中查到。

#### 离线（air-gapped）部署

Community 图库默认开启，会从 Presenton 社区服务读取演示设计。离线部署必须关闭它：

```env
PRESENTON_COMMUNITY_ENABLED=false
```

使用 Docker Compose 时，请在启动前把该值加入 `docker-compose.yml` 同目录的 `.env`；使用 `docker run` 时传入 `-e PRESENTON_COMMUNITY_ENABLED=false`。这样会从界面中移除 Community，并阻止后端发送社区图库与设计参考请求。

#### LLM 与 API Key

服务商设置按账号角色管理：管理员可以查看和修改共享 Key，普通用户只能拿到脱敏后的运行时配置。旧的 `CAN_CHANGE_KEYS` 变量已被忽略，可从现有部署中删除。缺少服务商配置时，登录状态与首次账号初始化仍然可用，管理员可在「设置」里完成配置。

| 变量 | 取值 / 默认值 | 用途 |
| --- | --- | --- |
| **PRESENTON_PUBLIC_URL** | 可选 URL | 浏览器可访问的 Presenton 源地址，例如 `http://localhost:5001` 或 `https://slides.example.com`。生成的下载、编辑与预览链接都使用该源地址。 |
| **PRESENTATION_GENERATION_MODE** | `both`（默认）、`standard`、`smart` | 控制界面与 MCP 服务中可用的生成模式。只填单一模式会隐藏模式选择器；`smart` 还会隐藏模板相关功能。详见 **[演示生成模式指南](docs/presentation-generation-modes.md)**。 |
| **PRESENTON_COMMUNITY_ENABLED** | `true`（默认）、`false` | 控制云端 Community 图库与设计参考。离线部署请设为 `false`，以隐藏该功能并停止社区 API 请求。 |
| **PRESENTON_COMMUNITY_API_URL** | `https://api.presenton.ai/api/v3/community/presentations`（默认） | Community API 基地址。请求会带上目录或正的演示 ID，且不跟随重定向；请填写服务的最终 API 地址。 |
| **LLM** | `openai`、`deepseek`、`google`、`vertex`、`azure`、`bedrock`、`openrouter`、`fireworks`、`together`、`cerebras`、`anthropic`、`litellm`、`lmstudio`、`ollama`、`custom`、`codex` | 选择文本 LLM 服务商。 |
| **OPENAI_API_KEY** | `LLM=openai` 时必填 | OpenAI API Key。 |
| **OPENAI_MODEL** | `gpt-4.1`（默认） | OpenAI 模型。 |
| **DEEPSEEK_API_KEY** | `LLM=deepseek` 时必填 | DeepSeek API Key。 |
| **DEEPSEEK_MODEL** | `deepseek-chat`（默认） | DeepSeek 模型。 |
| **DEEPSEEK_BASE_URL** | `https://api.deepseek.com`（默认） | DeepSeek 基地址。 |
| **GOOGLE_API_KEY** | `LLM=google` 时必填 | Google API Key。 |
| **GOOGLE_MODEL** | `models/gemini-2.0-flash`（默认） | Google 模型。 |
| **VERTEX_MODEL** | `gemini-3.8-flash`（默认） | Vertex AI 模型。 |
| **VERTEX_API_KEY** | 可选 | Vertex Express API Key 认证。 |
| **VERTEX_PROJECT** / **VERTEX_LOCATION** | 可选（成对） | GCP 项目凭据认证；不要与 `VERTEX_API_KEY` 同时使用。 |
| **VERTEX_BASE_URL** | 可选 URL | Vertex 网关或基地址覆盖。 |
| **AZURE_OPENAI_MODEL** | `LLM=azure` 时必填 | Azure 部署名或模型名。 |
| **AZURE_OPENAI_API_KEY** | `LLM=azure` 时必填 | Azure OpenAI API Key。 |
| **AZURE_OPENAI_API_VERSION** | 必填，例如 `2024-10-21` | Azure OpenAI API 版本。 |
| **AZURE_OPENAI_ENDPOINT** / **AZURE_OPENAI_BASE_URL** | 至少填写一个 | Azure OpenAI 端点。 |
| **AZURE_OPENAI_DEPLOYMENT** | 可选 | Azure 部署名覆盖。 |
| **BEDROCK_REGION** | `us-east-1`（默认） | AWS Bedrock 区域。 |
| **BEDROCK_MODEL** | `LLM=bedrock` 时必填 | 标准模型 ID 或完整的推理配置文件 ARN，会作为 `modelId` 传给 Bedrock Converse。详见 **[Amazon Bedrock 指南](docs/amazon-bedrock.md)**。 |
| **BEDROCK_API_KEY** | 可选 | Bedrock API Key 认证，可替代 AWS 密钥。 |
| **BEDROCK_AWS_ACCESS_KEY_ID** / **BEDROCK_AWS_SECRET_ACCESS_KEY** | 未设置 `BEDROCK_API_KEY` 时需成对提供 | Bedrock 的 AWS 凭据认证。 |
| **BEDROCK_AWS_SESSION_TOKEN** | 可选 | AWS 会话令牌。 |
| **BEDROCK_PROFILE_NAME** | 可选 | AWS profile 名称。 |
| **OPENROUTER_API_KEY** | `LLM=openrouter` 时必填 | OpenRouter API Key。 |
| **OPENROUTER_MODEL** | `openai/gpt-4o`（默认） | OpenRouter 模型。 |
| **OPENROUTER_BASE_URL** | `https://openrouter.ai/api/v1`（默认） | OpenRouter 基地址。服务商发现只接受默认地址或此处的服务器配置地址，且不跟随重定向；请配置代理的最终 API 地址。 |
| **OPENROUTER_PROVIDER_ORDER** | 可选，逗号分隔 | 服务商路由顺序。 |
| **OPENROUTER_ALLOW_FALLBACKS** | `true` / `false` | 可选的回退服务商覆盖开关。 |
| **OPENROUTER_REQUIRE_PARAMETERS** | `true` / `false` | 只路由到支持全部请求参数的服务商。 |
| **OPENROUTER_DATA_COLLECTION** | `allow` / `deny` | 可选的数据收集策略。 |
| **OPENROUTER_ZDR** | `true` / `false` | 可选的零数据留存要求。 |
| **FIREWORKS_API_KEY** | `LLM=fireworks` 时必填 | Fireworks API Key。 |
| **FIREWORKS_MODEL** | 例如 `accounts/fireworks/models/llama-v3p1-8b-instruct` | Fireworks 模型。 |
| **FIREWORKS_BASE_URL** | `https://api.fireworks.ai/inference/v1`（默认） | Fireworks 基地址。 |
| **TOGETHER_API_KEY** | `LLM=together` 时必填 | Together AI API Key。 |
| **TOGETHER_MODEL** | 例如 `openai/gpt-oss-20b` | Together AI 模型。 |
| **TOGETHER_BASE_URL** | `https://api.together.ai/v1`（默认） | Together AI 基地址。模型发现要求为最终 HTTP(S) API 基地址、不带查询串或片段，且不跟随重定向。 |
| **CEREBRAS_API_KEY** | `LLM=cerebras` 时必填 | Cerebras API Key。 |
| **CEREBRAS_MODEL** | `gpt-oss-120b`（默认） | Cerebras 模型。 |
| **CEREBRAS_BASE_URL** | `https://api.cerebras.ai/v1`（默认） | Cerebras 基地址。 |
| **ANTHROPIC_API_KEY** | `LLM=anthropic` 时必填 | Anthropic API Key。 |
| **ANTHROPIC_MODEL** | `claude-sonnet-5-5`（默认） | Anthropic 模型。 |
| **CODEX_MODEL** | `LLM=codex` 时必填 | 从已连接的 ChatGPT 账号动态目录中选择的精确模型 ID。参见 [ChatGPT 模型发现](docs/chatgpt-model-discovery.md)。OAuth 流程使用端口 `1455` 作为回调端口。 |
| **CUSTOM_LLM_URL** | `LLM=custom` 时必填 | OpenAI 兼容基地址。服务端必须实现 `POST /v1/chat/completions`；只提供某个服务商专用的补全端点是不够的。自定义端点无需支持 `response_format` JSON Schema：Presenton 改用提示词请求结构化 JSON。模型发现支持本地服务与代理前缀，要求 URL 不带查询串或片段，且不跟随重定向。 |
| **CUSTOM_LLM_API_KEY** | 视服务商而定 | 自定义服务商的 API Key。 |
| **CUSTOM_MODEL** | `LLM=custom` 时必填 | 自定义服务商的模型 ID。 |
| **LITELLM_BASE_URL** | `LLM=litellm` 时必填 | LiteLLM 代理或网关基地址。 |
| **LITELLM_API_KEY** | 可选 | LiteLLM API Key。 |
| **LITELLM_MODEL** | `gpt-4.1`（默认） | LiteLLM 模型。 |
| **LMSTUDIO_BASE_URL** | `http://localhost:1234/v1`（默认） | LM Studio 基地址；省略 `/v1` 时会自动补上。 |
| **LMSTUDIO_API_KEY** | 可选 | LM Studio API Key。 |
| **LMSTUDIO_MODEL** | 例如 `openai/gpt-oss-20b` | LM Studio 模型。 |
| **DISABLE_THINKING** | `true` / `false` | 在支持的服务商（包括 DeepSeek）上关闭思考（thinking）。 |
| **WEB_GROUNDING** | `true` / `false` | 默认开启联网搜索。 |
| **WEB_SEARCH_PROVIDER** | `auto`、`native`、`searxng`、`tavily`、`exa`、`firecrawl`、`keenable`、`webrouter`、`tinyfish` | 选择搜索模式。`auto` 对 OpenAI、Google、Anthropic 使用原生搜索，其余情况在未选定外部服务商时不开启搜索。 |
| **WEB_SEARCH_MAX_RESULTS** | `5`（默认），最大 `10` | 加入模型上下文的外部搜索结果上限。 |
| **SEARXNG_BASE_URL** | 可选 URL | 自托管 SearXNG 的基地址。 |
| **TAVILY_API_KEY**、**EXA_API_KEY**、**FIRECRAWL_API_KEY**、**TINYFISH_API_KEY** | 可选 | 托管搜索服务的凭据。 |
| **KEENABLE_API_KEY** | 可选 | Keenable 无需 Key 即可使用，配置 Key 可提高速率限制。 |
| **KEENABLE_SEND_CONTEXT** | 可选 | 默认关闭，仅当设为 `on` 时生效。与 Keenable 搜索同时开启时，Presenton 还会发送模型根据公开任务上下文撰写的一段目标描述、每次运行随机生成的会话 ID 以及模型 ID；未设置或为其他值时均不发送。 |
| `webrouter` 服务商 | 无需 Key | [WebRouter](https://github.com/Nimbleway/webrouter) 通过无需 Key 的后端搜索并自动回退。开启联网搜索时，它还会读取提示词中最多三个公开页面链接，并把正文加入上下文。该服务商会忽略环境中的搜索服务商 Key。 |
| **EXTENDED_REASONING** | `true` / `false` | 在支持的服务商上开启扩展推理。 |
| **LLM_GENERATION_PROFILE** | `fast`、`balanced`（默认）、`deep`、`model_max` | 全局生成档位。 |
| **LLM_MAX_OUTPUT_TOKENS** | 可选正整数 | 输出 token 预算覆盖值。当前的 ChatGPT/Codex 传输不会把它作为服务商硬性输出上限执行。 |
| **LLM_CONTEXT_WINDOW** | 可选正整数 | AI 编辑器的上下文 token 上限。对自定义/本地模型请设为实际部署上限，否则编辑器会使用模型元数据，未知别名按 32,768 处理。预算计算会为消息与工具 schema 预留安全余量，压缩较早的上下文，并在服务商报超限时重试一次。 |
| **MAX_OUTLINE_WORDS** | `100`（默认），正整数 | 每页生成、编辑或 `slides_markdown` 大纲的字数上限。 |
| **LLM_REASONING_MODE** | `auto`、`enabled`、`disabled` | 全局推理模式覆盖。 |
| **LLM_REASONING_EFFORT** | `default`、`none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max` | 推理强度（reasoning effort）覆盖。 |
| **LLM_REASONING_BUDGET_TOKENS** | 可选非负整数 | 推理 token 预算。 |

<!-- Brave 与 Serper 搜索服务商及其凭据在测试完成前保持隐藏。 -->

所有高级文本服务商设置都是可选的。在「设置」或新手引导中使用 **重置高级设置** 可清除覆盖值，回退到应用/服务商默认值。

对于 `LLM=custom`，标准模式下的大纲生成以及幻灯片结构选择、幻灯片内容生成、幻灯片编辑等结构化步骤使用 prompt-based JSON，而不是 `response_format` JSON Schema，因此支持流式返回纯文本或围栏 Markdown JSON 的本地与代理端点。若首次大纲响应无法解析，Presenton 会带上格式修复指令重试一次。要排查大纲失败，可设置 `PRESENTON_OUTLINE_DEBUG=1` 记录服务商路由、请求参数、结束原因、响应长度与解析结果；再加上 `PRESENTON_OUTLINE_DEBUG_RAW=1` 可包含截断并脱敏后的提示词/响应片段（API Key、Authorization 头与 Cookie 永远不会被记录）。这些开关需手动开启，未接入 `docker-compose.yml`；需要时用 `-e` 或 `docker compose` 覆盖传入。

#### Ollama

当 **LLM** 为 **ollama** 时使用：

| 变量 | 取值 / 默认值 | 用途 |
| --- | --- | --- |
| **OLLAMA_URL** | 例如 Docker 中填 `http://host.docker.internal:11434` | Ollama HTTP API 基地址。支持本地服务与代理路径前缀。模型发现与下载会拒绝带查询串/片段的 URL 和重定向；请配置最终的 API 基地址。 |
| **OLLAMA_MODEL** | 例如 `llama3.2:3b` | Ollama 模型名。 |
| **START_OLLAMA** | `false`（默认）、`true` | 允许容器入口脚本（`start.js`）安装 Ollama 并运行 `ollama serve`。 |

#### 演示记忆（Mem0 OSS）

Mem0 使用本地 Qdrant + SQLite（OSS），记忆按演示文稿隔离。

现在 Docker 运行时默认把 Mem0 指向本地 Ollama 兼容的 LLM 端点，因此不再仅为初始化就需要 OpenAI Key。如果要用 OpenAI，把 `MEM0_LLM_BASE_URL` / `MEM0_LLM_API_KEY` 设为你的 OpenAI 兼容端点与 Key。
Docker 镜像在构建时会安装默认 spaCy 模型（`en_core_web_sm`），Mem0 每次运行无需额外准备即可启动。

| 变量                         | 用途                                                                                                          |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| **MEM0_ENABLED**             | **true**/false（compose 默认 **true**）。                                                                       |
| **MEM0_LLM_MODEL**           | Mem0 LLM 模型名（compose 默认 **`llama3.1:latest`** 或 `OLLAMA_MODEL`）。                                       |
| **MEM0_LLM_API_KEY**         | OpenAI 兼容客户端的 Mem0 LLM API Key 占位值（compose 默认 **`ollama`**）。                                      |
| **MEM0_LLM_BASE_URL**        | Mem0 LLM 基地址（compose 默认 **`OLLAMA_URL`** 或 `http://host.docker.internal:11434`）。                        |
| **MEM0_DIR**                 | 根目录（compose 默认 **`/app_data/mem0`**）。                                                                   |
| **MEM0_EMBEDDER_PROVIDER**   | 向量化后端（compose 默认 **`fastembed`**）。                                                                    |
| **MEM0_EMBEDDER_MODEL**      | 模型 ID（compose 默认 **`BAAI/bge-small-en-v1.5`**）。                                                          |
| **MEM0_EMBEDDING_DIMS**      | 向量维度（compose 默认 **384**）。                                                                              |
| **MEM0_SPACY_MODEL**         | 可选的 spaCy 模型覆盖（默认 **`en_core_web_sm`**）。                                                            |
| **MEM0_REQUIRE_SPACY_MODEL** | 保持 **true**（默认）。仅当你明确希望 Mem0 在缺少 spaCy 词形还原时仍可运行时，才设为 false。                    |

#### 在无法下载向量模型的情况下运行

图标搜索与 Mem0 使用本地 [FastEmbed](https://github.com/qdrant/fastembed) 模型，二者都不是生成演示文稿所必需的。若模型无法加载（无网络、Hugging Face 主机被屏蔽，或缓存只下载了一半），生成仍会完成：幻灯片使用占位图标，Mem0 则自动关闭直到服务重启。每个功能在每个进程中只尝试一次。未设置 `HF_HUB_OFFLINE=1` 时，FastEmbed 会重试下载约 40 秒后放弃。

| 模型 | 使用方 | 缓存位置 |
| --- | --- | --- |
| `sentence-transformers/all-MiniLM-L6-v2` | 图标搜索 | `PRESENTON_FASTEMBED_ICON_CACHE_DIR`。未设置时使用随应用附带的副本（`servers/fastapi/fastembed_cache`，桌面版同样内置），否则用 `<APP_DATA_DIRECTORY>/fastembed_cache` |
| `BAAI/bge-small-en-v1.5`、`Qdrant/bm25` | Mem0 | `FASTEMBED_CACHE_PATH`（FastEmbed 默认为 `<系统临时目录>/fastembed_cache`） |

Docker 镜像会在构建时下载全部三个模型，并在断网状态下验证可加载，因此容器运行时无需下载任何内容。桌面版只内置图标模型，不含 Mem0 模型。

要完全离线运行：

1. 在一台可联网的机器上，于 `servers/fastapi` 目录填充缓存：`FASTEMBED_CACHE_PATH=/path/to/cache PRESENTON_FASTEMBED_ICON_CACHE_DIR=/path/to/cache uv run python scripts/warm_fastembed_cache.py`。
2. 把该目录复制到离线主机，将 `FASTEMBED_CACHE_PATH` 与 `PRESENTON_FASTEMBED_ICON_CACHE_DIR` 指向它，并设置 `HF_HUB_OFFLINE=1`，这样缺文件时约一秒即失败，而不再重试下载。
3. 如果 Mem0 日志出现 `NO_SUCHFILE` 或 `Could not load model`，说明缓存不完整（例如系统临时目录中的文件被清理）。删除该缓存目录重新填充，或把 `FASTEMBED_CACHE_PATH` 指向不会被系统清理的目录。
4. 若要完全跳过 Mem0，设置 `MEM0_ENABLED=false`。生成过程不依赖它。

#### 文档解析（LiteParse）

| 变量                  | 用途                                   |
| ------------------------- | ----------------------------------------- |
| **LITEPARSE_DPI**         | OCR 渲染 DPI（compose 默认 **120**）。 |
| **LITEPARSE_NUM_WORKERS** | 工作进程数（compose 默认 **1**）。     |

#### 数据库

| 变量 | 取值 / 默认值 | 用途 |
| --- | --- | --- |
| **DATABASE_URL** | 可选 SQLAlchemy URL | 配置数据库；未设置时应用使用 app data 下的 SQLite。 |
| **MIGRATE_DATABASE_ON_STARTUP** | `true`（默认）、`false` | 启动时执行数据库迁移。仅当迁移由外部管理时才设为 `false`。 |

#### 图像生成

这些变量与 `docker-compose.yml` 一致。**`IMAGE_PROVIDER`** 选择后端（`pexels`、`pixabay`、`gemini_flash`、`nanobanana_pro`、`gpt-image-2`、`gpt-image-2.5-flare`、`gpt-image-2.5-sunburst`、`comfyui`、`open_webui`）。OpenAI 图像模式使用 **OPENAI_API_KEY**，Gemini 图像模式使用 **GOOGLE_API_KEY**（与 LLM 部分相同的 Key）。

| 变量 | 取值 / 默认值 | 用途 |
| --- | --- | --- |
| **DISABLE_IMAGE_GENERATION** | `true` / `false` | 关闭幻灯片配图生成。 |
| **ENABLE_PARALLEL_IMAGE_GENERATION** | `true`（默认）、`false` | 允许并发请求图像服务商。对速率限制严格的服务商请设为 `false`。 |
| **IMAGE_PROVIDER** | `pexels`、`pixabay`、`gemini_flash`、`nanobanana_pro`、`gpt-image-2`、`gpt-image-2.5-flare`、`gpt-image-2.5-sunburst`、`comfyui`、`open_webui`、`openai_compatible` | 选择图像后端。 |
| **PEXELS_API_KEY** | `IMAGE_PROVIDER=pexels` 时必填 | Pexels 图库 API Key。 |
| **PIXABAY_API_KEY** | `IMAGE_PROVIDER=pixabay` 时必填 | Pixabay 图库 API Key。 |
| **GPT_IMAGE_2_QUALITY** | `low`、`medium`（默认）、`high` | GPT Image 2 图像质量。 |
| **GPT_IMAGE_2_5_QUALITY** | `low`、`medium`（默认）、`high`、`xhigh`、`max`、`auto` | GPT Image 2.5 Flare 与 Sunburst 共用的图像质量。 |
| **COMFYUI_URL** / **COMFYUI_WORKFLOW** | `IMAGE_PROVIDER=comfyui` 时必填 | 自托管 ComfyUI 的端点与工作流 JSON。 |
| **OPEN_WEBUI_IMAGE_URL** / **OPEN_WEBUI_IMAGE_API_KEY** | `IMAGE_PROVIDER=open_webui` 时必填 | Open WebUI 的 API 根地址（`http://host:8080/api/v1`；只填源地址会自动补 `/api/v1`）与 API Key。 |
| **OPENAI_COMPAT_IMAGE_BASE_URL** / **OPENAI_COMPAT_IMAGE_API_KEY** / **OPENAI_COMPAT_IMAGE_MODEL** | `IMAGE_PROVIDER=openai_compatible` 时必填 | 把图像请求发送到 OpenAI 兼容的 `/v1/images/*` 端点，例如 LiteLLM、Azure 或 vLLM 网关。 |

未设置图像服务商、但配置了 OpenAI 凭据时，Presenton 默认使用 `gpt-image-2.5-flare`（`medium` 质量）。想改用 Sunburst 请设置 `IMAGE_PROVIDER=gpt-image-2.5-sunburst`。两者都使用 `OPENAI_API_KEY` 与 `GPT_IMAGE_2_5_QUALITY`。

已有的 `IMAGE_PROVIDER=gpt-image-1.5` 与 `gpt-image-1.5-2025-12-16` 配置会自动迁移到 `gpt-image-2.5-flare`。除非显式设置了 `GPT_IMAGE_2_5_QUALITY`，否则保留原来的 `GPT_IMAGE_1_5_QUALITY` 取值。旧的质量变量仅用于迁移。

已有的 `IMAGE_PROVIDER=dall-e-3` 配置会自动迁移到 `gpt-image-2`。旧值 `standard` 映射为 `medium`，`hd` 映射为 `high`。可设置 `GPT_IMAGE_2_QUALITY` 选择其他质量。

并行图像生成开关对所有出图场景都生效：首次演示生成、幻灯片编辑与重新生成、直接的图像请求，以及助手的图像工具。

#### 遥测

| 变量 | 取值 / 默认值 | 用途 |
| --- | --- | --- |
| **DISABLE_ANONYMOUS_TRACKING** | `true` / `false` | 设为 `true` 关闭匿名遥测。 |

#### 多用户认证

Presenton 支持多个账号，每个用户拥有独立工作区。第一个账号会成为主管理员，可在 **管理 → 用户** 中创建、重置或删除其他账号。

已有的单用户安装会自动升级：当前账号变为主管理员，其演示文稿、模板、任务及其他归属数据仍挂在该账号下。

##### 设置主管理员

新安装时，打开 Presenton 并按账号设置界面操作即可。对于无人值守的 Docker 部署，可在首次启动时用环境变量创建主管理员：

```bash
docker run -it --name presenton \
  -p 5001:80 \
  -e AUTH_USERNAME=admin \
  -e AUTH_PASSWORD=change-this-password \
  -v "./app_data:/app_data" \
  ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win
```

用户名至少 3 个字符，新密码至少 8 个字符。升级后，原有的 6～7 位密码仍然有效。

##### 认证相关环境变量

| 变量 | 用途 |
| --- | --- |
| **AUTH_USERNAME** | 首次启动创建主管理员时使用的用户名；在轮换或恢复时也可用于修改用户名。 |
| **AUTH_PASSWORD** | 用于首次设置、轮换或恢复的密码。使用下面任一个开关时必填。 |
| **AUTH_OVERRIDE_FROM_ENV**=[true/false] | 下次启动时用环境变量覆盖主管理员的凭据，适用于由部署系统托管凭据轮换的场景。 |
| **RESET_AUTH**=[true/false] | 在不替换账号及其数据的前提下恢复对现有主管理员的访问。 |

##### 指向内网地址的 Webhook

管理员创建的 Webhook 可以调用任意地址，包括你内网中的服务；其他用户创建的 Webhook 只能调用公网地址。把 **ALLOW_PRIVATE_WEBHOOKS**=true 设为 true 可允许所有用户调用内网地址。

##### Presenton Cloud 服务商

Presenton Cloud 是可选的、整个安装共用的生成服务商，它不是自托管实例的认证方式。请先创建或登录本地管理员账号，再从服务商引导流程中连接 Presenton。

只有本地管理员可以连接、替换或断开该服务商。浏览器会显示一个简短的设备码，并打开托管的 Presenton 授权页面。授权通过后，委托访问令牌与可轮换的刷新令牌会被加密保存为一条全局服务商凭据，永远不会返回给浏览器，也不会按本地用户存储。

选择 Presenton 作为文本服务商会保存 `LLM=presenton`。此后演示生成与文档上传都走 Presenton Cloud API 及其令牌。仅连接服务商并不会改变生成行为：当选择了其他服务商时，原有本地生成链路保持不变。断开连接会撤销并删除全局凭据，并取消选中 Presenton。

无需注册 OAuth 客户端、配置 client secret 或任何环境配置。官方构建已内置云端地址与第一方公开的 device-flow client ID。

要从环境变量轮换凭据：

```bash
docker stop presenton
docker rm presenton
docker run -it --name presenton \
  -p 5001:80 \
  -e AUTH_USERNAME=admin \
  -e AUTH_PASSWORD=new-secure-password \
  -e AUTH_OVERRIDE_FROM_ENV=true \
  -v "./app_data:/app_data" \
  ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win
```

账号恢复使用同样的命令，把 `AUTH_OVERRIDE_FROM_ENV=true` 换成 `RESET_AUTH=true`。两种操作都会保留管理员的用户 ID 及其归属数据，并使现有浏览器会话与 API Key 失效。启动成功后请移除这个一次性开关。

> [!IMPORTANT]
> 不要通过删除 `app_data/userConfig.json` 中的认证字段来重置访问权限。Presenton 在其中保存了主管理员凭据的哈希恢复副本以及会话签名密钥。请使用上面的恢复变量，以保留数据库账号及其归属关系。

退出登录请打开 **设置 → 其他 → 退出登录**。

#### API 与 MCP 认证

Presenton 在 `/mcp` 暴露一个与客户端无关的 MCP 2025-11-25 Streamable HTTP 端点。开启认证后，REST API 与 MCP 客户端使用同一把由管理员发放、绑定用户的 API Key。浏览器 JWT Cookie 不能作为 MCP 凭据。

1. 管理员先创建目标 Presenton 用户，然后以已认证的管理员会话调用
   `POST /api/v1/admin/api-keys`，请求体为
   `{"user_id":"...","label":"My API client","expiry_days":90}`。响应中包含新生成的 Key。查看列表与吊销分别使用
   `GET /api/v1/admin/api-keys` 和
   `POST /api/v1/admin/api-keys/{api_key_id}/revoke`。
   管理员还可以通过
   `GET /api/v1/admin/api-keys/{api_key_id}/token` 再次安全地显示该 Key。

2. 把任意 Streamable HTTP MCP 客户端配置为在每次请求中发送生成的
   `sk-presenton-...` Key：

```json
{
  "servers": {
    "presenton": {
      "url": "http://localhost:5001/mcp",
      "type": "http",
      "headers": {
        "Authorization": "Bearer sk-presenton-0123456789abcdef.REPLACE_WITH_SECRET"
      }
    }
  },
  "inputs": []
}
```

说明：

- 上面示例使用 VS Code 的 `.vscode/mcp.json` 格式。在 Open WebUI 或其他兼容 MCP 客户端中，请使用等价的 Streamable HTTP 与 bearer 头配置。
- API Key 保留一份 Argon2 认证哈希与一份加密的、仅管理员可取回的可恢复副本。默认 90 天后过期，且完全代表所选的那个 Presenton 用户。同一把 Key 可认证通用 REST 端点与 MCP，但不能登录浏览器或修改管理员/服务商设置。
- API Key 在 MCP 进程内部会被换成短期有效的内部用户会话，长期 Key 永远不会被转发给演示文稿相关 API。
- 通过管理 API 吊销 Key 立即生效。
- 标准模式、Smart 模式与模板生成工具都会返回异步任务 ID，需轮询 `get_job_status` 直到 `completed` 或 `error`；模板列表是即时返回的。
- MCP 只暴露轮询式的 Smart 流程（先 `start_smart_presentation`，再 `get_job_status`），因此标准模式与 Smart 模式使用同一套任务模型。
- `upload_template_assets` 一次调用可上传一个 PPTX 及其替换字体，并返回 `start_template_generation` 所需的数据。
- `upload_files` 以 base64 接收参考文档与图片，返回用户范围内的路径，可原样传给标准模式或 Smart 模式生成。
- 外部 REST API 与 MCP 访问在 Electron 桌面应用中不可用（`PRESENTON_ELECTRON=true`），其本地 HTTP 服务属于应用内部服务。Electron 默认无需账号登录，每次启动会生成一个私有凭据供自身的应用与导出请求使用，匿名本地客户端无法访问这些服务。MCP 服务在桌面端保持关闭。
- `/app_data` 下只对外提供资源子目录；配置、数据库与日志永远不会作为 Web 资源暴露。文档预览读取器只接受允许的资源/临时目录内的 `.txt` 文档，并拒绝导出任务 JSON 与私有应用文件。

> 说明：上面列出的 LLM 与图像变量在 `.env` 中设置后，会由 **`docker-compose.yml`** 转发。

<br>
<br>

**按服务商给出的 docker run 示例**

变量与 compose 相同；直接使用 `docker run` 时用 `-e` 代替 `.env`。

- 使用 OpenAI
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="openai" -e OPENAI_API_KEY="******" -e IMAGE_PROVIDER="gpt-image-2.5-flare" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Google
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="google" -e GOOGLE_API_KEY="******" -e IMAGE_PROVIDER="gemini_flash" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Vertex AI（API Key 模式）
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="vertex" -e VERTEX_API_KEY="******" -e VERTEX_MODEL="gemini-3.8-flash" -e IMAGE_PROVIDER="gemini_flash" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Azure OpenAI
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="azure" -e AZURE_OPENAI_API_KEY="******" -e AZURE_OPENAI_MODEL="gpt-4.1" -e AZURE_OPENAI_API_VERSION="2024-10-21" -e AZURE_OPENAI_ENDPOINT="https://YOUR-RESOURCE.openai.azure.com" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Amazon Bedrock（按需模型 ID）——推理配置文件、IAM 与故障排查见 **[docs/amazon-bedrock.md](docs/amazon-bedrock.md)**。
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="bedrock" -e BEDROCK_REGION="us-east-1" -e BEDROCK_AWS_ACCESS_KEY_ID="******" -e BEDROCK_AWS_SECRET_ACCESS_KEY="******" -e BEDROCK_MODEL="us.anthropic.claude-haiku-4-5-20251001-v1:0" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Amazon Bedrock（推理配置文件 ARN，例如 Claude Sonnet 4.6）
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="bedrock" -e BEDROCK_REGION="us-east-1" -e BEDROCK_AWS_ACCESS_KEY_ID="******" -e BEDROCK_AWS_SECRET_ACCESS_KEY="******" -e BEDROCK_MODEL="arn:aws:bedrock:us-east-1:YOUR_ACCOUNT_ID:inference-profile/us.anthropic.claude-sonnet-4-6" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Fireworks
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="fireworks" -e FIREWORKS_API_KEY="******" -e FIREWORKS_MODEL="accounts/fireworks/models/llama-v3p1-8b-instruct" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Together AI
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="together" -e TOGETHER_API_KEY="******" -e TOGETHER_MODEL="openai/gpt-oss-20b" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Ollama
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="ollama" -e OLLAMA_MODEL="llama3.2:3b" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="*******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 Anthropic
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="anthropic" -e ANTHROPIC_API_KEY="******" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 LM Studio（本地）
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e LLM="lmstudio" -e LMSTUDIO_BASE_URL="http://host.docker.internal:1234" -e LMSTUDIO_MODEL="openai/gpt-oss-20b" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 OpenAI 兼容的 LLM API
    <pre><code class="language-bash">docker run -it -p 5001:80  -e LLM="custom" -e CUSTOM_LLM_URL="http://*****" -e CUSTOM_LLM_API_KEY="*****" -e CUSTOM_MODEL="llama3.2:3b" -e IMAGE_PROVIDER="pexels" -e  PEXELS_API_KEY="********" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 带 GPU 支持运行 Presenton
  要用 Ollama 模型获得 GPU 加速，需要安装并配置 NVIDIA Container Toolkit，让 Docker 容器可以访问 NVIDIA GPU。
  安装配置完成后，加上 `--gpus=all` 参数即可启用 GPU 支持：
    <pre><code class="language-bash">docker run -it --name presenton --gpus=all -p 5001:80 -e LLM="ollama" -e OLLAMA_MODEL="llama3.2:3b" -e IMAGE_PROVIDER="pexels" -e PEXELS_API_KEY="*******" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

- 使用 OpenAI 兼容的图像服务商

  这会把所有幻灯片配图请求都经由你的 OpenAI 兼容网关（LiteLLM、Azure、vLLM 等）转发，而文本 LLM 的配置保持独立：
    <pre><code class="language-bash">docker run -it --name presenton -p 5001:80 -e IMAGE_PROVIDER="openai_compatible" -e OPENAI_COMPAT_IMAGE_BASE_URL="https://proxy.example.com/v1" -e OPENAI_COMPAT_IMAGE_API_KEY="******" -e OPENAI_COMPAT_IMAGE_MODEL="gpt-image-1" -v "./app_data:/app_data" ghcr.io/mamamii/presenton:v0.9.13-beta-zh-win</code></pre>

#

### ✨ 通过 API 生成演示文稿

**生成演示文稿**

<p>
<strong>端点：</strong> <code>/api/v1/ppt/presentation/generate</code><br>
<strong>方法：</strong> <code>POST</code><br>
<strong>Content-Type：</strong> <code>application/json</code>
</p>

<p>
<strong>认证（API Key）：</strong><br>
除公开的认证端点外，所有 <code>/api/v1/</code> 路由都需要认证。管理员在 <strong>管理 → API Key</strong> 中创建访问密钥，并把该 <code>sk-presenton-...</code> 密钥以 <code>Authorization: Bearer YOUR_KEY</code> 的形式发送。API Key 以其所属用户的身份行事，不能调用仅限浏览器会话的管理员端点。
</p>

**请求体**

<table>
<thead>
<tr>
<th>参数</th>
<th>类型</th>
<th>必填</th>
<th>说明</th>
</tr>
</thead>
<tbody>

<tr>
<td><code>content</code></td>
<td>string</td>
<td>是</td>
<td>用于生成演示文稿的主要内容。使用 <code>slides_markdown</code> 且没有额外的整体提示词时，传空字符串。</td>
</tr>

<tr>
<td><code>slides_markdown</code></td>
<td>string[] | null</td>
<td>否</td>
<td>为每一页提供一个 Markdown 字符串，而不让 Presenton 生成幻灯片大纲。数组长度决定页数。</td>
</tr>

<tr>
<td><code>instructions</code></td>
<td>string | null</td>
<td>否</td>
<td>额外的生成指令。</td>
</tr>

<tr>
<td><code>tone</code></td>
<td>string</td>
<td>否</td>
<td>
文本语气（默认：<code>"default"</code>）。  
可选值：<code>default</code>、<code>casual</code>、<code>professional</code>、
<code>funny</code>、<code>educational</code>、<code>sales_pitch</code>
</td>
</tr>

<tr>
<td><code>verbosity</code></td>
<td>string</td>
<td>否</td>
<td>
内容密度（默认：<code>"standard"</code>）。  
可选值：<code>concise</code>、<code>standard</code>、<code>text-heavy</code>
</td>
</tr>

<tr>
<td><code>web_search</code></td>
<td>boolean</td>
<td>否</td>
<td>开启联网搜索接地（默认：<code>false</code>）。</td>
</tr>

<tr>
<td><code>n_slides</code></td>
<td>integer</td>
<td>否</td>
<td>要生成的页数。省略时自动判断。使用 <code>slides_markdown</code> 时以其数组长度为准，<code>n_slides</code> 可省略。</td>
</tr>

<tr>
<td><code>language</code></td>
<td>string</td>
<td>否</td>
<td>演示文稿语言（默认：<code>"English"</code>）。</td>
</tr>

<tr>
<td><code>template</code></td>
<td>string</td>
<td>否</td>
<td>模板名称（默认：<code>"general"</code>）。</td>
</tr>

<tr>
<td><code>include_table_of_contents</code></td>
<td>boolean</td>
<td>否</td>
<td>是否包含目录页（默认：<code>false</code>）。</td>
</tr>

<tr>
<td><code>include_title_slide</code></td>
<td>boolean</td>
<td>否</td>
<td>是否包含标题页（默认：<code>true</code>）。</td>
</tr>

<tr>
<td><code>files</code></td>
<td>string[] | null</td>
<td>否</td>
<td>
生成时使用的文件。  
请先通过 <code>/api/v1/ppt/files/upload</code> 上传。
</td>
</tr>

<tr>
<td><code>export_as</code></td>
<td>string</td>
<td>否</td>
<td>
导出格式（默认：<code>"pptx"</code>）。  
可选值：<code>pptx</code>、<code>pdf</code>
</td>
</tr>

</tbody>
</table>

**响应**

<pre><code class="language-json">{
  "presentation_id": "string",
  "path": "string",
  "edit_path": "string"
}</code></pre>

**示例（curl + API Key）**

<pre><code class="language-bash">curl \
  -X POST http://localhost:5001/api/v1/ppt/presentation/generate \
  -H "Authorization: Bearer sk-presenton-YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
   "content": "Introduction to Machine Learning",
    "n_slides": 5,
    "language": "English",
    "template": "general",
    "export_as": "pptx"
  }'</code></pre>

**示例：用 `slides_markdown` 提供每一页的内容**

数组中的每一项对应一页。用普通的 Markdown 标题、列表、强调与表格来描述面向听众的内容。API schema 目前仍要求提供 `content` 字段，因此当你不需要额外的整体提示词时，请传空字符串。

<pre><code class="language-bash">curl \
  -X POST http://localhost:5001/api/v1/ppt/presentation/generate \
  -H "Authorization: Bearer sk-presenton-YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "",
    "slides_markdown": [
      "# Acme Q2 Review\n\nRevenue grew **18% year over year** while customer retention reached 94%.",
      "# What changed\n\n- Enterprise revenue increased 24%\n- Support response time fell to 42 minutes\n- Expansion revenue offset slower new-logo growth",
      "# Next quarter\n\n1. Launch the self-service onboarding flow\n2. Expand the enterprise pilot program\n3. Reduce infrastructure cost per account by 10%"
    ],
    "template": "general",
    "language": "English",
    "export_as": "pdf"
  }'</code></pre>

**示例：为图表或表格版式提供数值数据**

带数值列的 Markdown 表格有助于 Presenton 选择兼容的图表或表格版式。你可以用 `instructions` 给出演示层面的视觉指示，而不会把这些指示写进幻灯片可见文字中。

<pre><code class="language-bash">curl \
  -X POST http://localhost:5001/api/v1/ppt/presentation/generate \
  -H "Authorization: Bearer sk-presenton-YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "",
    "slides_markdown": [
      "# Regional revenue\n\n| Region | Q1 | Q2 |\n| --- | ---: | ---: |\n| North America | 2.4 | 2.9 |\n| Europe | 1.7 | 2.1 |\n| Asia Pacific | 1.1 | 1.6 |",
      "# Key takeaway\n\nAsia Pacific grew fastest at **45%**, while North America remained the largest market."
    ],
    "instructions": "Use a bar chart for slide 1 and an emphasis layout for slide 2.",
    "template": "general",
    "export_as": "pptx"
  }'</code></pre>

<blockquote>
<strong><code>slides_markdown</code> 的工作方式：</strong>
它会跳过 AI 大纲生成，但并不是确定性的 Markdown 到幻灯片渲染器。
Presenton 仍会用已配置的文本 LLM 选择合适的版式，并把每一项 Markdown 映射到模板的结构化字段中，因此文字可能被改写以适配版式。
数组最多提供 50 项。每项默认限制 100 个词，超出部分会被截断。自托管部署可用
<code>MAX_OUTLINE_WORDS</code> 调整每页字数上限。
</blockquote>

**响应示例**

<pre><code class="language-json">{
  "presentation_id": "d3000f96-096c-4768-b67b-e99aed029b57",
  "path": "/app_data/d3000f96-096c-4768-b67b-e99aed029b57/Introduction_to_Machine_Learning.pptx",
  "edit_path": "/presentation?id=d3000f96-096c-4768-b67b-e99aed029b57"
}</code></pre>

<blockquote>
<strong>注意：</strong>  
请在 <code>path</code> 与 <code>edit_path</code> 前面拼上你服务器的根 URL，才能得到可用的链接。
</blockquote>

**文档与教程**

<ul>
  <li>
    <a href="https://docs.presenton.ai/v3/get-started/quickstart">
      部署 Presenton
    </a>
  </li>
  <li>
    <a href="https://docs.presenton.ai/v3/get-started/api-introduction">
      完整 API 文档
    </a>
  </li>
  <li>
    <a href="https://docs.presenton.ai/v3/guide/using-presenton-api">
      5 分钟通过 API 生成演示文稿
    </a>
  </li>
  <li>
    <a href="https://docs.presenton.ai/tutorial/generate-presentation-from-csv">
      用 AI 从 CSV 创建演示文稿
    </a>
  </li>
  <li>
    <a href="https://docs.presenton.ai/tutorial/create-data-reports-using-ai">
      用 AI 创建数据报告
    </a>
  </li>
</ul>

#

### 🚀 路线图

公开路线图见 GitHub Projects：<https://github.com/orgs/presenton/projects/2>

---

## 关于本中文文档

- 本文是 [README.md](./README.md) 的简体中文版，内容对应本 fork 默认分支，并额外补充了上文「本轮修订说明」。
- 环境变量名、命令、接口字段等保持英文原样，便于与官方文档及 `docker-compose.yml` 对照。
- 上游项目：[presenton/presenton](https://github.com/presenton/presenton) · 官方文档：[docs.presenton.ai](https://docs.presenton.ai/) · 许可证：[Apache 2.0](./LICENSE)

---

## 免责声明

本版本基于开源项目 [Presenton](https://github.com/presenton/presenton) 进行二次开发，主要提供中文界面、功能修复及使用体验优化。

原项目采用 Apache License 2.0 开源许可证，相关版权归原权利人所有。本版本为非官方社区维护版本，与原项目开发团队无隶属关系。

本软件按“原样”提供，不提供任何明示或暗示的担保。
