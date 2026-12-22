# SubHarbor

面向低性能 NAS 的本地 AI 字幕补全服务：自动扫描电影与剧集目录，发现缺少中文字幕的视频后，在 CPU 上用 faster-whisper 或 SenseVoice 识别语音，再调用 Ollama 或 llama.cpp 上的量化小模型翻译，并在视频旁写入同名 SRT。全程本地运行，不依赖独立显卡与云端 API。

## 功能

- **增量扫描**：启动时、定时（默认 30 分钟）或手动扫描媒体目录；按文件大小与修改时间识别新增/变化文件，忽略隐藏目录、`@eaDir`、`#recycle` 等 NAS 系统目录以及自定义排除规则。
- **中文字幕检测**：查找视频同目录及 `Subs` / `Subtitles` 等字幕子目录中的外挂字幕（文件名与视频名不区分大小写），识别 `zh` / `chs` / `chi` / `zh-CN` / `简体` 等语言标签；无标签时读取字幕内容按中文字符占比判断，支持 SRT / ASS / SSA / VTT 及 UTF-8、GB18030、Big5、UTF-16 编码。同时通过 ffmpeg 识别 MKV / MP4 等容器内嵌的中文字幕轨道（语言标签、轨道标题，或抽取未标注语言文本轨道前段判断内容）；对没有字幕轨的视频，先用语音活动检测定位对白片段并在这些片段与画面下部区域抽帧做 OCR，画面已有中文硬字幕（排除日文假名台词）时跳过转写与翻译。
- **低资源语音识别**：faster-whisper（CTranslate2 `int8` 量化）与 SenseVoice Small（ONNX `int8`，粤语/中文专用）两种引擎，纯 CPU 推理；音频按时长分段（默认 600 秒）并逐段落盘检查点。开启 VAD 时先对过轻的段落做自动增益，再按语音段分组分别识别，时间戳映射回原音频时间轴，避免跨长静音拼出超长字幕或时间飘移。SenseVoice 对粤语和普通话混合对白同样有效，60 秒音频在 2 线程 CPU 上约数秒完成。
- **粤语 / 双语对白**：识别语言选「粤语」（或使用 SenseVoice 自动检测）时，粤语对白会连同粤语用字、同音误字一起交给本地翻译模型整理为规范书面中文；同一部片只要任一分段或任一句出现粤语，整部任务都会进入翻译，粤语/普通话混合对白统一输出通顺的简体或繁体书面语字幕（不再把粤语误当普通中文跳过翻译）。
- **本地翻译**：Ollama 原生接口或 llama.cpp 的 OpenAI 兼容接口；填入服务地址后自动检测本地模型并可选择填入；按条数与字符数分批，输出行数不符时自动对半拆分重试；译文写入 SQLite 缓存，重复台词不重复请求。
- **访问验证**：密码登录默认开启，首次访问注册管理员账号，登录后可在设置页添加成员、修改密码或关闭登录验证。
- **任务队列**：并发上限 1–4、优先级、暂停/恢复、取消、失败退避重试，失败任务可直接点「重试」重新入队；服务重启后自动恢复运行中任务并从检查点续跑。批量重试按钮只在「失败」状态栏中显示，并会跳过源文件已不存在的任务。
- **单页 Web 界面**：按 SwiftUI 风格设计的桌面侧边栏与移动端底部标签栏，支持浅色 / 深色 / 跟随系统，无外部前端依赖。

## 工作流程

1. 扫描媒体目录；已有中文字幕（外挂或内嵌）的视频记为 `has_zh`，缺失的进入队列（关闭「自动生成字幕」时只记录不排队）。任务开始前再检测画面硬字幕，命中则记为 `has_zh` 并跳过。

2. ffmpeg 解析媒体信息并抽取 16 kHz 单声道 WAV；抽取过程按已处理时长上报进度，超过 180 秒没有任何进展会中止任务并提示原因；片源音轨局部损坏时跳过坏包，保留已成功解码的音频继续后续流程。
3. 按 `chunk_seconds` 切分音频，逐块用所选引擎（Whisper 或 SenseVoice）转写，每块结果写入 `chunks/transcript_XXXX.json`；开启 VAD 时按 10 秒分块自动增益、按语音段分组识别并映射回原时间轴。SenseVoice 对白按约 8 秒语音段输出字幕行。
4. 合并字幕文本，按 `translator_batch_size` / `translator_batch_chars` 分批送本地模型翻译，每批写入 `translate/batch_XXXX.json`；原始语音为普通话且目标为 `简体中文` 时跳过翻译，直接使用识别文本；粤语（含粤语/普通话混合）始终进入翻译，并在提示中要求把粤语口语整理为规范书面语。
5. 汇总写出 SRT 到视频同目录：`<视频同名><output_suffix>`，默认 `电影.mkv` → `电影.zh.srt`。

## 排除规则

在「设置 → 媒体与扫描 → 排除规则」添加文件夹、文件名或通配符并保存；保存后立即取消并清理命中的已有任务与媒体记录，之后的扫描不再处理这些路径。

- 文件夹：`/media/movies/预告片`（目录下全部视频跳过）、`trailers`（任意层级名为 trailers 的文件夹）
- 文件：`sample.mkv`、`/media/movies/a.sample.mkv`
- 通配符：`*.sample.mkv`、`movies/Subs`、`movies/**`
- 绝对路径以 `/` 开头，其余相对媒体目录；匹配不区分大小写。

## 快速开始（Docker Compose）

1. 编辑 `docker-compose.yml`，把 `/volume1/video:/media` 与 `/volume1/docker/subharbor:/data` 改为 NAS 上的实际路径（SMB / WebDAV 挂载目录扫描不到，需使用本地卷路径）。
2. 准备翻译服务（见下一节）；不翻译可在启动后到「引擎」页把后端改为「不翻译」。
3. 构建并启动：

   ```bash
   docker compose up -d --build
   ```

   国内网络可用 `docker build --build-arg` 指定镜像源（`BASE_IMAGE`、`PIP_INDEX_URL`、`APT_MIRROR`），再执行 `docker compose up -d --no-build`。

   已有离线镜像包时无需构建，直接导入后启动：

   ```bash
   docker load -i subharbor-1.1.11-linux-amd64.tar
   docker compose up -d --no-build
   ```
4. 打开 `http://NAS_IP:8080`，首次访问先注册管理员账号并登录；在「引擎」页选择并下载语音识别模型（普通话/英语选 `Small` 约 460 MB；粤语/粤语普通话混合对白选 `SenseVoice` 约 240 MB，识别语言选「粤语」或「自动检测」），然后到「媒体库」点「立即扫描」。

## 翻译服务

### Ollama

```bash
ollama pull qwen2.5:1.5b-instruct
```

- 宿主机运行 Ollama：compose 已通过 `extra_hosts` 映射 `host.docker.internal`，默认地址 `http://host.docker.internal:11434` 可直接使用。Linux 宿主机若 Ollama 只监听回环地址，需以 `OLLAMA_HOST=0.0.0.0:11434` 启动。

### llama.cpp

```bash
llama-server -m qwen2.5-1.5b-instruct-q4_k_m.gguf \
  --host 0.0.0.0 --port 8080 --ctx-size 4096 --alias qwen2.5-1.5b-instruct
```

在「引擎 → 本地翻译」中把后端改为 `llama.cpp`，服务地址填 `http://host.docker.internal:8080`（或实际 IP），模型名与 `--alias` 一致。

### 自动检测模型

在「引擎 → 本地翻译」填入服务地址后自动请求服务的模型列表（Ollama 用 `/api/tags`，llama.cpp 用 `/v1/models`），在「选择模型并填入…」下拉框里选中即可写入模型名称；也可点「检测模型」手动刷新。

### 模型选择

推荐使用指令微调的小参数模型：Qwen2.5 1.5B Instruct（约 1–1.5 GB 内存）或 Qwen2.5 0.5B Instruct（约 0.5–0.8 GB 内存）。qwen3 系列默认开启思考模式，输出包含推理过程，不符合逐行编号的字幕翻译格式，不建议直接使用；如确需使用，请确认服务端已关闭思考模式并先点「测试翻译」验证输出格式。

## 语音识别模型

- 在线下载：在「引擎」页点击「下载并加载模型」，模型缓存到 `<数据目录>/models/whisper`（容器内为 `/data/models/whisper`）。国内网络可设置环境变量 `HF_ENDPOINT=https://hf-mirror.com`。SenseVoice 会依次尝试 `HF_ENDPOINT`、`hf-mirror.com`、`huggingface.co` 下载 `model.int8.onnx` 与 `tokens.txt`，已存在的文件不会重复下载。
- 手动下载：`https://hf-mirror.com/Systran/faster-whisper-small` 或 `https://huggingface.co/Systran/faster-whisper-small`（其他规模把末尾 `small` 换成 `tiny` / `base` / `medium`）；「引擎」页的未下载提示里也带当前模型的这两个链接。
- 离线部署：把上面仓库的全部文件放到 `/data/models/whisper/faster-whisper-small`（即宿主机数据目录下的 `models/whisper/faster-whisper-small`，其他规模把目录名里的 `small` 换成对应值，包含 `model.bin`、`config.json`、`tokenizer.json`、`vocabulary.txt`），刷新页面即自动识别，无需设置环境变量；目录和文件需对容器运行用户可读（默认 UID/GID 10001，可用 `PUID` / `PGID` 指定，启动时会把数据目录归属改为该 ID）。也可以把 `whisper_model`（或 `SUBHARBOR_WHISPER_MODEL`）设为任意包含 `model.bin` 的目录路径。

| 模型 | 约占用（下载 / 磁盘） | 适用场景 |
| --- | --- | --- |
| `tiny` | 75 MB | 内存 ≤ 2 GB，速度快但准确率一般 |
| `base` | 145 MB | 内存受限，普通话对白 |
| `small` | 460 MB | 推荐，准确率与内存均衡 |
| `medium` | 1.5 GB | CPU 较强、对准确率要求高 |
| `sensevoice` | 240 MB | **粤语 / 粤语普通话混合对白首选**，中文识别快且准（SenseVoice Small ONNX int8） |

- SenseVoice 手动下载：`https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17` 或 `https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17`，只需把 `model.int8.onnx` 与 `tokens.txt` 放到 `/data/models/whisper/sensevoice/`；「引擎」页未下载提示里也带这个链接。
- 粤语设置建议：模型选 `SenseVoice`，识别语言选「粤语」（含粤语/普通话混合）或「自动检测」。仅当检测到普通话且目标为简体中文时跳过翻译；粤语对白会先由翻译模型还原为规范书面中文，不会直接输出充满同音误字的粤语转写。
- 旧款 Whisper 模型没有粤语语言 token：若选「粤语」+ `small`/`medium`，会自动回退到 `zh` 识别但仍按粤语触发翻译；准确度不如 SenseVoice，建议粤语片使用 SenseVoice。

## 环境变量

所有设置项都可用 `SUBHARBOR_<字段名大写>` 覆盖，优先级：环境变量 > 界面保存值（SQLite）> 默认值；被环境变量覆盖的字段在界面中锁定、不可修改。列表用英文逗号分隔，布尔值接受 `true/false/1/0/yes/no/on/off`。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `SUBHARBOR_DATA_DIR` | `/data` | 数据目录：数据库、任务检查点、模型缓存 |
| `SUBHARBOR_MEDIA_ROOTS` | `/media` | 媒体目录列表 |
| `SUBHARBOR_EXCLUDE_PATTERNS` | 空 | 排除规则列表，逗号分隔；支持绝对路径、相对媒体目录路径与通配符 |
| `SUBHARBOR_OUTPUT_SUFFIX` | `.zh.srt` | 输出字幕后缀，必须以字幕扩展名结尾 |
| `SUBHARBOR_AUTO_GENERATE` | `true` | 扫描到缺失字幕的视频时自动入队 |
| `SUBHARBOR_HARD_SUBTITLE_DETECT` | `true` | 对白片段抽帧 OCR 识别画面中文硬字幕（无字幕轨视频首次检测需数十秒 CPU） |
| `SUBHARBOR_SCAN_ON_STARTUP` | `true` | 服务启动后扫描一次 |
| `SUBHARBOR_SCAN_INTERVAL_MINUTES` | `30` | 定时扫描间隔，`0` 关闭 |
| `SUBHARBOR_MIN_FILE_SIZE_MB` | `1` | 小于该大小的视频跳过 |
| `SUBHARBOR_WHISPER_LANGUAGE` | `auto` | `auto` / `zh` / `yue` / `en` / `ja` / `ko` / `fr` / `de` / `es` / `ru`；粤语片建议 `yue` |
| `SUBHARBOR_BILINGUAL` | `false` | 双语字幕（原文 + 译文） |
| `SUBHARBOR_WHISPER_MODEL` | `small` | `tiny` / `base` / `small` / `medium` / `sensevoice`，或本地模型目录 |
| `SUBHARBOR_WHISPER_COMPUTE_TYPE` | `int8` | `int8` / `int8_float32` / `float32` |
| `SUBHARBOR_WHISPER_CPU_THREADS` | `2` | 推理线程数，建议不超过物理核心数的一半 |
| `SUBHARBOR_WHISPER_BEAM_SIZE` | `1` | 束搜索宽度，越大越慢 |
| `SUBHARBOR_WHISPER_VAD` | `true` | VAD 静音过滤（按语音段分组转写并保持时间轴对齐） |
| `SUBHARBOR_WHISPER_LANGUAGE` | `auto` | 识别语言，`auto` 为自动检测 |
| `SUBHARBOR_WHISPER_INITIAL_PROMPT` | 空 | 初始提示词，可填人名、专有名词 |
| `SUBHARBOR_WHISPER_MODEL_DIR` | 空 | 自定义模型目录，空则用 `<数据目录>/models/whisper` |
| `SUBHARBOR_WHISPER_LOCAL_ONLY` | `false` | 仅使用本地模型，不访问模型仓库 |
| `SUBHARBOR_CHUNK_SECONDS` | `600` | 音频分段时长（60–3600 秒） |
| `SUBHARBOR_TRANSLATOR_BACKEND` | `ollama` | `ollama` / `llamacpp` / `none` |
| `SUBHARBOR_TRANSLATOR_BASE_URL` | `http://host.docker.internal:11434` | 翻译服务地址 |
| `SUBHARBOR_TRANSLATOR_MODEL` | `qwen2.5:1.5b-instruct` | 模型名称 |
| `SUBHARBOR_TRANSLATOR_NUM_CTX` | `4096` | Ollama 上下文长度 |
| `SUBHARBOR_TRANSLATOR_TEMPERATURE` | `0.2` | 采样温度 |
| `SUBHARBOR_TRANSLATOR_TIMEOUT_SECONDS` | `180` | 单批请求超时 |
| `SUBHARBOR_TRANSLATOR_BATCH_SIZE` | `12` | 每批最多字幕条数 |
| `SUBHARBOR_TRANSLATOR_BATCH_CHARS` | `900` | 每批最大字符数 |
| `SUBHARBOR_TRANSLATE_TARGET` | `简体中文` | `简体中文` / `繁体中文` |
| `SUBHARBOR_TRANSLATE_HINT` | 空 | 术语表与风格提示，会拼入系统提示词 |
| `SUBHARBOR_MAX_CONCURRENT_TASKS` | `1` | 同时处理的任务数（1–4） |
| `SUBHARBOR_TASK_MAX_ATTEMPTS` | `3` | 单个任务最大尝试次数 |
| `SUBHARBOR_KEEP_TEMP_FILES` | `false` | 成功后保留任务工作目录 |
| `SUBHARBOR_FFMPEG_BIN` | `ffmpeg` | ffmpeg 可执行文件路径 |
| `PUID` | `10001` | 容器运行 UID，启动时同步调整 `/data` 归属 |
| `PGID` | `10001` | 容器运行 GID |
| `SUBHARBOR_AUTH_ENABLED` | `true` | 密码登录验证，关闭后无需登录即可访问 |

## 资源参考

- Whisper `small` + `int8`：模型与运行时内存约 1 GB 以内；`base` 约 0.5 GB；`medium` 约 2 GB 以上。
- Ollama `qwen2.5:1.5b-instruct`：约 1–1.5 GB 内存。
- 「small + 1.5B 翻译」单任务约需 2–3 GB 内存。
- 内存 ≤ 2 GB 的 NAS：`tiny` 或 `base` + `qwen2.5:0.5b-instruct`（或 `none`）。
- 转写速度取决于 CPU 单核性能与线程数，通常明显慢于实时；长视频建议让服务在夜间按队列顺序处理。状态栏与任务页可随时暂停队列或取消任务。

## 字幕命名与覆盖规则

- 输出路径为视频同目录下的 `<视频同名><输出后缀>`。
- 若目标路径已存在且不是中文字幕，依次退让到 `<视频同名>.zh.srt`、`<视频同名>.subharbor.srt`，不覆盖已有的外文字幕。
- 视频同目录或 `Subs` / `Subtitles` 等子目录下已存在中文字幕（`xxx.zh.srt`、`xxx.chs&eng.ass`、内容为中文的 `xxx.srt` 等），或容器内嵌中文字幕轨道（如 MKV 里的 `chi` / `简体中文` 轨道）的视频不入队，媒体库标记为「已有字幕」/「内嵌字幕」。
- 没有外挂/内嵌字幕轨的视频在任务开始前抽帧 OCR：优先在检测到对白的时间点抽帧，对白稀疏的剧集也能命中；画面已有中文硬字幕则跳过并标记为「画面字幕」；检测结果按文件指纹缓存（算法升级后旧缓存自动失效重检），重复扫描不会重复识别，日文假名、英文或纯画面不误判。OCR 不可用或已关闭「画面硬字幕识别」时，可在媒体库点「忽略」。
- 任务开始前与转写完成进入翻译前都会重新检查字幕；扫描发现外部新增的中文字幕会取消排队任务，并请求正在运行的任务停止。
- 已生成的 SRT 被删除后，下一次扫描会重新入队。

## 断点续传与重试

- 每个任务的工作目录为 `/data/work/task-<id>/`：`audio.wav`、`chunks/chunk_XXXX.wav`、`chunks/transcript_XXXX.json`、`translate/batch_XXXX.json`。所有文件先写临时文件再原子替换，进程中断不会留下半截文件。
- 服务重启后，`running` 任务退回队列，已完成的音频分段与翻译批次直接复用。
- 翻译服务不可用、译文格式异常等瞬时错误按 30 秒、60 秒、120 秒……（上限 600 秒）退避重试，达到 `task_max_attempts` 后标记失败。
- 文件不存在、无音轨、媒体损坏、时长为 0、无有效语音、目录不可写等永久错误直接失败，不重试。
- 提取音频时 ffmpeg 的错误输出写入临时文件而非管道，损坏片源刷出大量解码错误不会把进程卡死；抽取输出按 `-progress` 实时上报，进度长期不动即判定无进展并中止。
- 抽取音频使用 `aresample=async=1:first_pts=0`：片源音轨在个别位置损坏丢帧或时间戳跳变时自动补静音，保持 WAV 时间轴与视频画面一致，避免后续字幕整体提前错位（例如《门徒》在 57 分钟处出现约 16 秒偏移）。
- 任务成功后清理工作目录；`keep_temp_files` 设为 `true` 可保留。

## API

交互式文档：`/api/docs`（OpenAPI：`/api/openapi.json`）。

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/health` | 健康检查 |
| `GET /api/system` | 版本、主机、运行时长、内存、负载、磁盘 |
| `GET /api/dashboard` | 总览：队列计数、媒体库统计、当前任务、最近任务、事件、引擎状态 |
| `GET /api/settings` / `PUT /api/settings` | 读取 / 保存设置（校验失败返回 422） |
| `GET /api/engines/status?refresh=true` | Whisper 与翻译服务状态，`refresh=true` 跳过翻译状态缓存 |
| `POST /api/engines/whisper/prepare` | 下载并加载 Whisper 模型 |
| `POST /api/engines/whisper/unload` | 卸载模型释放内存 |
| `POST /api/engines/translator/test` | 用已保存的翻译配置翻译一句测试文本 |
| `POST /api/engines/translator/models` | 按后端与服务地址检测本地模型列表 |
| `GET /api/auth/status` | 登录开关、当前登录用户、是否已有账号 |
| `POST /api/auth/register` / `login` / `logout` / `password` | 注册（首个账号为管理员）/ 登录 / 退出 / 修改密码 |
| `POST /api/scan` / `GET /api/scans` | 触发扫描（可传 `{"root": "..."}` 扫描子目录）/ 扫描记录 |
| `GET /api/tasks` / `POST /api/tasks` | 任务列表（`status`、`q`、`limit`、`offset`）/ 直接创建任务 |
| `GET /api/tasks/{id}` | 任务详情 |
| `POST /api/tasks/{id}/retry` / `cancel` / `priority` | 重试 / 取消 / 调整优先级 |
| `GET /api/tasks/{id}/subtitle` | 读取已生成字幕内容 |
| `DELETE /api/tasks/{id}` / `POST /api/tasks/clear` | 删除单个任务记录 / 按状态批量清理 |
| `GET /api/media` / `POST /api/media/{id}/enqueue` / `ignore` | 媒体列表 / 加入队列 / 忽略 |
| `POST /api/queue/pause` / `resume` | 暂停 / 恢复队列 |

## 界面

桌面端（侧边栏 + 工具栏）与移动端（底部标签栏 + 底部弹出面板），随系统切换浅色/深色主题。

| 桌面总览 | 桌面任务队列 | 移动端总览 | 移动端任务详情 |
| --- | --- | --- | --- |
| ![桌面总览](docs/screenshots/desktop-01-overview.png) | ![桌面任务](docs/screenshots/desktop-02-tasks.png) | ![移动总览](docs/screenshots/mobile-01-overview.png) | ![移动详情](docs/screenshots/mobile-03-task-sheet.png) |

更多截图见 `docs/screenshots/`。

## 本地开发与测试

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt    # Linux / macOS 用 .venv/bin/python
.venv/Scripts/python -m pytest -q
```

- 测试默认使用模拟转写/翻译引擎与假媒体文件；`TestRealFfmpeg` 使用 `imageio-ffmpeg` 自带的 ffmpeg 验证真实音频抽取与分段。
- 启动开发服务（需要本机有 ffmpeg）：

  ```bash
  SUBHARBOR_DATA_DIR=./data .venv/Scripts/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8080
  ```

- 只能以单进程运行（`--workers 1`），队列调度器、扫描定时器与 SQLite 写锁都在进程内。

## 验证范围与已知限制

- 镜像 `ghcr.io/apadn/subharbor:1.1.11`（同 `:latest`，约 1.8 GB）：184 项自动化测试通过；无头浏览器实测「批量重试 (N)」仅在任务队列的「失败」筛选下出现，其余筛选均隐藏；针对《门徒》整片定位到音轨坏帧被丢弃后累计提前（约 400–600 秒间跳变约 16 秒，57 分钟处偏移约 15.7 秒），改用 `aresample=async=1:first_pts=0` 后容器内抽取 57 分钟片段时长与源一致；容器内实测 SenseVoice 自动下载模型（约 27 秒）并处理 60 秒对白完整流水线，粤语片段（《火龙对决》150 秒）从 Whisper small 的大量同音错字变为可读粤语转写（约 6 秒），随后经模拟翻译服务确认粤语提示词送达、翻译结果写入 SRT；混合语言测试确认任一分段为粤语时整部任务都会翻译。离线包为 `dist/subharbor-1.1.11-linux-amd64.tar`。
- 翻译请求、状态探测与界面联调使用本地模拟 Ollama / llama.cpp HTTP 服务验证；Whisper 使用真实 faster-whisper-small 权重、SenseVoice 使用真实 ONNX 权重在容器内跑通对白完整流水线，未接真实大模型翻译整部电影。
- 镜像面向 `linux/amd64`，未在 ARM64 NAS 上验证。
- 仅支持 CPU 推理，不启用 CUDA / OpenVINO。
- 密码登录、注册、改密与模型自动检测已在真实服务上完成浏览器走查（桌面 + 移动端，Ollama 与 llama.cpp 检测走本地模拟服务），见 `docs/screenshots/auth-*.png`、`engine-0*.png`。
- 首次下载模型需要容器可访问 Hugging Face（或配置的 `HF_ENDPOINT` 镜像）；网络不通时可从「引擎」页给出的链接手动下载。
- 无转写速度基准数据，不同 CPU 差异较大。

## 许可证

本项目以 [MIT 协议](LICENSE) 开源。
