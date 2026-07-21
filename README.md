# 飞书 GTM 反馈问题周报 Skill

通过 `lark-cli` 读取飞书 GTM 问题跟踪表，生成问题标题和健康度，统计周期新增登记、可验收、闭环与进展，识别异常和疑似重复，并在飞书周报中生成高优先级问题路标。

## 主要能力

- 将问题描述提炼成不超过 20 字的纯问题标题。
- 自动计算已闭环、信息不完整、超时预警、临近到期和正常推进等健康度。
- 统计周期内新增登记、新增可验收、新增闭环和有进展的问题。
- 检查日期、状态、标题、重复问题和信息缺失等异常。
- 生成包含连续时间线、日期节点和状态卡片的飞书画板路标。
- 更新前后回读校验，检查标题错位、乱码和路标文字溢出。

## 依赖

- Codex 或兼容 AgentSkills 的智能体环境。
- 已安装并配置 `lark-cli`。
- 飞书应用具备电子表格、文档、知识库和画板相关权限。
- 配套的 `lark-shared`、`lark-sheets`、`lark-wiki`、`lark-doc`、`lark-whiteboard` Skills。

## 安装

将仓库克隆到本地 Skills 目录：

```powershell
git clone https://github.com/Ben-Li-Go/lark-gtm-weekly-reports.git "$HOME\.codex\skills\lark-gtm-weekly-reports"
```

也可以在 GitHub 页面选择 **Code → Download ZIP**，解压后把整个目录复制到：

```text
~/.codex/skills/lark-gtm-weekly-reports
```

安装后重新启动 Codex 或刷新 Skills 列表。

## 使用前配置

先完成飞书 CLI 初始化和用户授权：

```powershell
lark-cli config init --new
lark-cli auth login
lark-cli auth status --json --verify
```

使用时向智能体提供：

- GTM 问题跟踪表链接；
- 周报要创建到的知识库父节点链接；
- 统计周期；
- 可选的路标样式参考文档。

示例：

```text
使用 lark-gtm-weekly-reports，读取这个 GTM 问题跟踪表，
生成 7 月 13 日至今天的周报，并发布到这个知识库父节点。
```

## 目录结构

```text
lark-gtm-weekly-reports/
├── SKILL.md
├── agents/
├── references/
│   ├── 字段统计与健康度规则.md
│   └── 飞书周报与路标规范.md
└── scripts/
    └── 生成飞书GTM周报统计.py
```

## 安全提示

- 不要把 App Secret、Access Token、Refresh Token、Cookie 或账号密码提交到仓库。
- 不要在公开仓库中固化公司内部飞书链接、客户数据或生产环境地址。
- 发布或更新共享文档前，应确认目标范围并回读验证。
- 统计脚本只生成确定性 JSON 底稿，不会自动登录飞书或上传数据。

## 自定义

字段映射、健康度、标题规则和路标规范位于 `references` 目录。修改规则后，应同步检查 `SKILL.md` 和统计脚本，避免文字规则与机器校验不一致。
