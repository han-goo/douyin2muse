# douyin2muse · 短视频分镜助手

把抖音分享链接、本地视频或转写稿整理成分镜表、角色三视图提示词和可交给 Muse 的脚本包。你可以先核对台词、镜头时间和人物设定，再决定是否生成定模图。视频合成需要使用另外的视频工具。

[查看示例分镜](examples/sample_output/storyboard.md) · [角色设定](examples/sample_output/characters.md) · [完整 Muse 脚本](examples/sample_output/muse_prompt.md)

## 先试离线演示

安装 Python 3.9 或更高版本，在项目根目录执行以下命令。

```bash
python -m pip install -e .
python -m douyin2muse --mock -o demo-output
```

打开 `demo-output/muse_prompt.md` 查看原创故事《雨夜送伞》。示例包含 5 个镜头、2 个角色、2 个场景，总时长 32 秒。安装完成后，`--mock` 不需要网络、密钥或 FFmpeg。即便同时指定 `--gen-sheets`，程序也只写提示词，不请求图像服务。

## 处理自己的素材

真实素材需要支持 OpenAI 兼容对话接口的模型。将 [config.example.yaml](config.example.yaml) 复制为 `config.yaml`，按服务商说明填写 `llm.base_url` 和 `llm.model`。程序会在地址末尾自动补上 `/chat/completions`，因此地址通常以 `/v1` 结尾。用环境变量 `OPENAI_API_KEY` 提供密钥，或通过对应配置节的 `api_key_env` 指定已有的环境变量名。也可以用 `--config 路径` 读取其他配置。

| 已有素材 | 命令 | 需要准备 |
| --- | --- | --- |
| 只有转写稿 | `douyin2muse --from-transcript 台词.txt -o out` | 文本模型即可 |
| 本地视频和转写稿 | `douyin2muse --local-video demo.mp4 --from-transcript 台词.txt -o out` | FFmpeg 和支持图像的模型，跳过语音转写 |
| 只有本地视频 | `douyin2muse --local-video demo.mp4 -o out` | FFmpeg、语音转写和支持图像的模型 |
| 抖音公开分享链接 | `douyin2muse "完整的分享文案或链接" -o out` | 同本地视频，另需公开分享页和可访问的播放地址 |

**隐私与费用**　分镜服务会收到转写文本、标题、作者等素材信息，启用视觉分析时还会收到关键帧。云端转写会发送音频，出图服务会收到角色提示词。使用第三方服务前，请先确认素材授权、费用与数据处理方式。分享输出目录前，请检查文件中的原始链接、本地路径和转写内容。

### 转写稿格式

请用 UTF-8 保存，每行一句。推荐标注起止时间，单位为秒。

```text
[0.00-2.50] 雨停了吗？
[2.50-5.00] 刚停，我们走吧。
```

也可以整份使用纯文本。分享页提供视频时长时，程序会将时长均分给各行。本地视频配纯文本、单独使用转写稿或分享页未提供时长时，每行按 4 秒估算。请勿混用两种格式。没有图像时，所有镜头都会标记 `uncertain=true`，请逐项核对画面细节。

### 视频、语音与关键帧

- 提取关键帧或音频前，安装 [FFmpeg](https://ffmpeg.org/)，确保终端能运行 `ffmpeg -version` 和 `ffprobe -version`。
- 默认使用本地 faster-whisper 转写。执行 `python -m pip install -e ".[asr]"` 安装，首次使用可能下载模型。使用云端转写时，把 `asr.backend` 设为 `openai`，并按服务商要求修改 `asr.model`、地址和密钥变量名。
- 已有人工转写稿时，`--from-transcript` 可跳过语音识别。没有音轨的视频也可按此方式处理。`asr.backend: mock` 只替换转写环节，仍会调用分镜服务。要完全离线演示，请使用 `--mock`。
- 文本模型请加 `--no-vision`。此时程序跳过抽帧，仍会把转写稿交给分镜服务。使用视觉模型时，`--max-frames` 控制送入模型的关键帧数，默认上限为 12，设为 1 时仅取首帧。
- 分享文案支持 `v.douyin.com` 短链和 `www.douyin.com/video/…` 视频页。短链及分享页只跟随抖音域名内的跳转。下载使用分享页提供的播放地址，可能涉及视频分发域名。页面结构变化、访问受限或无播放地址时，请使用有权限处理的本地文件。

## 查看和使用结果

| 文件 | 用途 |
| --- | --- |
| `storyboard.md` | 核对每个镜头的时间、画面、台词、声音和转场 |
| `characters.md` | 检查角色外观及正面、侧面、背面三视图提示词 |
| `muse_prompt.md` | 交给 Muse 的完整说明，先确定角色，再逐镜头生成 |
| `storyboard.json` | 供其他程序读取的结构化分镜 |
| `meta.json` | 素材来源信息 |
| `transcript.txt` | 有转写内容时保存的带时间戳文本 |

可用 `--style "国风水墨"` 修改全局风格和角色三视图提示词，用 `--ratio 16:9` 指定目标画幅。默认画幅为 `9:16`，不会自动读取原片比例。请核对各镜头的提示词与全局风格是否一致。

要直接生成角色定模图，需在配置中将 `image` 下的 `enabled` 设为 `true` 并添加 `--gen-sheets`。脚本包会先保存，图像接口正常返回时图片写入 `character_sheets/`。处理分享链接时，程序还会下载 `source.mp4`，抽取的画面保存在 `keyframes/`。每份素材建议使用不同输出目录，以免覆盖之前的文件或混入旧素材。

## 开发与测试

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

测试模拟分享页面和模型响应，无需真实账号或接口密钥。安装 FFmpeg 后还会生成一段纯色测试视频，验证本地视频抽帧和转写稿输入。

本项目采用 [MIT 许可证](LICENSE)。请仅使用自有或获授权的素材。
