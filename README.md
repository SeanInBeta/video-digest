# video-digest

把一条 YouTube 视频做成简体中文笔记，存在你电脑上，不联网也能打开。你用的 agent 只要会读这个文件夹里的 `SKILL.md`，就能用。

Inspired by [zarazhang's YouTube Digest](https://github.com/zarazhangrui/youtube-digest).

youtube-digest 是个 Chrome 扩展，看 YouTube 的时候，旁边就能翻字幕、看中文、记笔记。这里做的是同一件事：你把链接丢给 agent，它用你自己的 [Supadata](https://supadata.ai) 密钥把字幕拉下来，再写成总结、一张能点的笔记页，还有一份中英对照的逐字稿。

## 产出

笔记写在**当前工作目录**的 `video-notes/<日期>_<视频ID>_<标题>/`，不写在 skill 目录里。

| 文件              | 内容                                                       |
| ----------------- | ---------------------------------------------------------- |
| `tldr.md`         | 一句话论点、按时间排列的要点、几条关键收获                 |
| `note.html`       | 单文件离线页。两个页签：思维导图，以及分段卡片加整条时间轴 |
| `transcript.html` | 带时间戳的原文和简体中文。可搜索，可切换原文 / 中文 / 双语 |
| `transcript.md`   | 同一份逐段稿的 Markdown                                    |

访谈和问答按轮次排：主持人、嘉宾、主持人。技术名词第一次出现时保留英文，放在全角括号里，例如自由现金流（Free Cash Flow）。

没指定要哪一种产出时：超过约 20 分钟的视频三份一起做；更短的会先问你要哪些。

## 安装

直接跟你的 agent 说：

> 从 https://github.com/SeanInBeta/video-digest 下载这个 skill，放到你读取 skills 的目录里。文件夹名保持 video-digest，SKILL.md 和其余文件都要在。这是给所有 agent 用的。

这个 skill 要用 [uv](https://docs.astral.sh/uv/)。脚本都是 `uv run` 跑的，第一次会自己把 `keyring` 装上。Windows 安装包大约 15 MB。没有 uv 的话，agent 会让你先装，不会改用 pip。

## 配置密钥

在 [Supadata](https://supadata.ai) 注册并创建 API key。在你自己的终端里输入密钥，不要贴进和 agent 的对话。

进入本目录后运行：

```
uv run scripts/setup_key.py
uv run scripts/setup_key.py --verify
```

`--verify` 只显示套餐和剩余额度，不打印密钥。

密钥经 `keyring` 写入本机保险箱：Windows 是凭据管理器，服务名 `supadata`，账户名 `api_key`。也可以改用环境变量 `SUPADATA_API_KEY`；两者都有时，保险箱里的密钥优先。

查看是否已保存（仍然不打印密钥）：

```
uv run scripts/setup_key.py --check
```

## 使用

把 YouTube 链接发给 agent，并说你要什么。例如：

- `https://www.youtube.com/watch?v=... 总结一下`
- `只要 TL;DR`
- `给我字幕翻译`
- `做个可视化页面`

目前只支持 YouTube（`youtube.com`、`youtu.be`、Shorts）。

## 额度

以 [Supadata 定价页](https://supadata.ai/pricing) 为准（2026-12-09 核对）：

- 免费账户每个月 100 credits，不结转到下个月
- 拉取一条已有字幕：1 credit
- 没有字幕、改走 AI 转写：每分钟 2 credits。每次都要你明确同意。拉取脚本会停在 `needs_confirmation`，不会擅自转写
- 返回的字幕语言对不上、再请求一次：再 1 credit

这里的简体中文由 agent 自己写，不调用 Supadata 的翻译接口。

同一条视频的结果缓存在输出目录里。之后重写笔记、改翻译，不会为同一步骤再扣费。要重新向 Supadata 拉取时，跟 agent 说刷新。

## 目录

```
SKILL.md                      agent 要遵循的步骤
scripts/fetch_transcript.py   拉字幕、按额度停下、写成段落
scripts/build_transcript.py   拼双语逐段稿（Markdown + 可搜索 HTML）
scripts/setup_key.py          把密钥存进本机保险箱
scripts/supadata_client.py    Supadata 客户端，密钥只从保险箱或环境变量读
references/                   TL;DR、可视化页、翻译、说话人切换的写法
assets/starter.html           可视化页的起点
```

## 许可

[MIT License](LICENSE)。
