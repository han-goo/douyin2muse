# douyin2muse

**解析抖音分享链接 → 提取完整分镜脚本 + 角色三视图定模 → 产出可直接交给 Muse 等视频生成 Agent 的动漫风格复刻指令包。**

你丢进来一条抖音分享链接，它还给你一个"高确定性"的脚本包：剧情、台词、时间轴、景别运镜逐镜头还原，主要角色附带三视图定模提示词与一致性锁定规则——Muse 拿到后先定模、再逐镜头生成，人物不走偏。

```
抖音分享文案/链接
      │  share_parser   短链溯源 → 作品元数据 → 视频下载
      ▼
   视频文件 ──────────┐
      │  transcribe   │  keyframes
      ▼               ▼
 带时间戳转写文本   场景切换关键帧
      └───────┬───────┘
              ▼  storyboard (LLM, 严格 JSON Schema + 程序校验)
        完整分镜脚本 Storyboard
              │  characters   三视图定模提示词 + 锁定规则
              ▼  render
┌─────────────────────────────────────────┐
│ storyboard.json   机器可读数据契约        │
│ storyboard.md     人类可读分镜脚本        │
│ characters.md     角色定模卡(三视图)      │
│ muse_prompt.md    ★ Muse 交接指令包      │
│ transcript.txt    带时间戳转写稿          │
│ meta.json         来源元数据              │
└─────────────────────────────────────────┘
```

## 特性

- **分享文案直接输入**：自动从"7.43 复制打开抖音…"这类文案中提取短链并溯源到作品。
- **完整分镜脚本**：每个镜头含唯一 ID、精确起止时间、景别、运镜、出镜角色、画面动作、动漫化画面提示词、逐字台词（说话人+情绪）、声音设计、转场。
- **角色三视图定模**：主要角色输出外观锁定规格 + 正面/侧面/背面三视图生成提示词 + 一致性锁定规则；可选 `--gen-sheets` 直接调用图像接口产出定模图。
- **高确定性设计**：台词逐字保留、时间轴以 ASR 为准、无法确认的画面细节显式标注 `uncertain`，禁止模型编造；JSON 输出经程序校验（ID 引用完整性、时间轴不重叠），失败自动带错误重试。
- **多后端可插拔**：ASR 支持 faster-whisper（本地免费）/ OpenAI 兼容云端；LLM 支持任意 OpenAI 兼容端点（OpenAI / 豆包·火山方舟 / DeepSeek / 通义 / 本地 vLLM）。
- **离线可验证**：`--mock` 用内置原创故事《雨夜送伞》跑通全链路，无需网络与 API Key。
- **兜底路径**：抖音风控导致解析失败时，可 `--local-video` 传入已下载视频；已有转写稿可 `--from-transcript` 跳过 ASR。

## 安装

```bash
git clone https://github.com/han-goo/douyin2muse.git
cd douyin2muse
pip install -e .            # 基础功能
pip install -e .[asr]       # 需要本地语音转写时
pip install -e .[dev]       # 开发/测试
```

依赖：Python ≥ 3.9；[ffmpeg](https://ffmpeg.org/)（关键帧提取与音频抽取必需）：

```bash
# Ubuntu/Debian
sudo apt install ffmpeg
# macOS
brew install ffmpeg
```

## 快速开始

**1）先离线跑通（无需任何 Key）：**

```bash
douyin2muse --mock -o examples/sample_output
```

**2）配置真实链路：**

```bash
cp config.example.yaml config.yaml   # 按需修改端点与模型
export OPENAI_API_KEY=sk-...         # 或指向你在 config 中自定义的环境变量名
```

**3）解析真实分享链接：**

```bash
douyin2muse "7.43 复制打开抖音，看看【某作者的作品】… https://v.douyin.com/xxxx/ …" -o out
```

**4）解析失败时的兜底：**

```bash
douyin2muse --local-video demo.mp4 -o out
douyin2muse --local-video demo.mp4 --from-transcript transcript.txt -o out
```

常用参数：`--style "国风水墨动漫"` 覆盖风格；`--ratio 16:9` 覆盖画幅；`--no-vision` 仅凭文本生成分镜；`--max-frames 16` 提高关键帧密度；`--gen-sheets` 生成定模图（需 `image.enabled: true`）。

## 交给 Muse 的正确姿势

1. 打开输出目录中的 **`muse_prompt.md`**，整体粘贴给 Muse。
2. **先执行第 2 节**：为每个角色生成三视图定模图（正面/侧面/背面），人工确认外观符合预期后锁定。
3. 再按第 4 节逐镜头生成：每个镜头都引用定模图与场景设定，时长按分镜表精确控制。
4. 按第 5 节时间轴组装、混音，交付前过一遍第 6 节一致性校验清单。
5. 标注 `uncertain` 的镜头允许 Muse 合理补全视觉细节，但剧情与台词不得改动。

`storyboard.json` 是同一份数据的机器可读版本，便于你写脚本做二次自动化。

## 输出结构

```
out/
├── muse_prompt.md      ★ 直接交给 Muse 的完整指令包
├── storyboard.json     结构化分镜（数据契约）
├── storyboard.md       人类可读分镜脚本
├── characters.md       角色定模卡 + 三视图提示词
├── transcript.txt      带时间戳转写稿
├── meta.json           来源元数据
├── source.mp4          下载的原视频（链接模式）
├── keyframes/          关键帧
└── character_sheets/   三视图定模图（--gen-sheets 时）
```

## 已知限制

- **抖音风控**：Web 端页面结构与风控策略经常变动，链接解析采用尽力而为策略；失败时请用 `--local-video` 兜底（自行下载视频后传入）。解析仅访问抖音官方域名，不跟随站外跳转。
- **无语音视频**：纯 BGM/字幕类视频没有可转写语音，分镜将主要依赖关键帧；建议配合 `--from-transcript` 提供人工整理的文案。
- **画面细节推断**：关闭视觉（`--no-vision`）或关键帧稀疏时，画面细节会标注 `uncertain`，这是刻意的诚实设计，不是缺陷。
- **三视图质量**：定模图由生成模型产出，锁定前请人工检查三视图一致性；这是防走偏流程中唯一必须人工把关的环节。

## 合规声明

本项目仅供个人学习、研究与二次创作实验。原视频的著作权归原作者所有：

- 请勿将复刻成品用于商业用途或冒充原作发布；
- 公开发布二创内容前请取得原作者授权，并遵守平台规则与相关法律法规；
- 使用者应对输入内容与产出内容的使用方式自行负责。

## 开发

```bash
pip install -e .[dev]
pytest -q
```

CI 会在 Python 3.11 / 3.12 上运行单元测试与 mock 全链路冒烟测试。

## License

[MIT](LICENSE)
