# OrangeVC 小智连接器

[English name: OrangeVC XiaoZhi Connector](docs/architecture.md)

> [!IMPORTANT]
> 本项目唯一官方源代码仓库为
> [Orange-ui0811/OrangeVC-XiaoZhi-Connector](https://github.com/Orange-ui0811/OrangeVC-XiaoZhi-Connector)。
> 官方可执行版本仅通过该仓库的
> [GitHub Releases](https://github.com/Orange-ui0811/OrangeVC-XiaoZhi-Connector/releases) 发布。
> Fork、第三方打包、网盘下载及其他仓库中的版本均不属于 OrangeVC 官方版本；
> 使用前请自行核对发布者、源代码、版本标签和 SHA-256 校验值。

## 凭据安全

以下内容均属于敏感凭据：

- 小智 MCP 地址及其中包含的 MCP Token；
- OrangeVC 设备令牌；
- OpenAI 兼容模型服务的 API Key；
- SSH 私钥、服务器账号及连接信息；
- 一次性设备绑定码。

请勿将这些内容提交到 Git 仓库，或发布到 Issue、讨论区、聊天记录、截图、录屏、
教学视频及普通文本配置文件中。连接器使用操作系统凭据库保存 MCP Token、设备令牌
和模型 API Key；如果怀疑凭据泄露，请立即在对应服务中撤销并重新生成。

自定义 MCP、模型服务和平台适配器可能接收用户输入或拥有与其实现相符的网络权限。
启用前请自行审查源代码、服务提供方、隐私政策和数据处理规则。

## 许可、官方身份与责任

- [Apache License 2.0](LICENSE)
- [中文使用风险与责任声明](DISCLAIMER.zh-CN.md)
- [OrangeVC 名称、商标与官方身份声明](TRADEMARKS.md)
- [官方 Release 与文件校验规则](RELEASES.md)
- [安全漏洞报告规则](SECURITY.md)

Apache License 2.0 允许使用、修改和分发代码，但不授予 OrangeVC 商标、品牌或
“官方版本”身份。修改版必须显著说明其修改和非官方性质，不得使用户误认为其获得
OrangeVC 官方认可、担保或技术支持。

一个本地运行、可扩展的小智 MCP 连接器。它让小智客户端通过语音调用
OrangeVC 的受控功能，同时保留平台原有的权限、确认、配额扣除和失败退款规则。
StackChan 是首个推荐设备，但不是使用本项目的前提。

> 当前版本：`v0.3.0`。OrangeVC 正式域名和 HTTPS 启用前，本仓库用于源码审阅、
> 本地开发及维护者通过 SSH 隧道联调，不代表公众可以直接连接生产服务。

## 能做什么

- 连接官方小智 MCP WSS，并自动重连和维持会话。
- 使用一次性绑定码把本机连接器绑定到 OrangeVC 账号。
- 通过语音使用配额查询、GitHub 榜单、智能分析、方案设计、上线体检、
  开源 Issue、任务和通知等 OrangeVC 流程。
- 固定菜单优先使用本地规则；用户可选用自己的 OpenAI 兼容模型辅助理解自由表达。
- 通过三个稳定接口扩展其他设备、平台和语音流程，无需修改连接核心。

## Windows 快速开始

要求 Windows 10/11 和 Python 3.11 或更高版本。下载源码或 Windows 启动包后，
双击：

```text
OrangeVC-XiaoZhi-Connector.cmd
```

首次运行会在当前目录创建 `.venv` 并安装依赖，之后直接打开连接器。

1. 正式环境选择“HTTPS 正式地址”，填写 OrangeVC 的 HTTPS 地址。
2. 电脑本机运行 OrangeVC 时选择“本机项目”，填写主机、端口和 API 地址。
3. 维护者联调可选择“SSH 隧道测试”，自行填写服务器、SSH 用户和私钥。
4. 打开绑定页面，在 OrangeVC 中生成一次性绑定码。
5. 填写设备名称、绑定码和小智 MCP 地址，点击“绑定并连接”。
6. 状态显示“已连接”后，对小智说“可以使用 OrangeVC 平台了吗”。

“本机项目”只接受 `127.0.0.1`、`localhost` 或 `::1`。例如后端运行在
`http://127.0.0.1:8080/api` 时，主机填写 `127.0.0.1`、端口填写 `8080`、
API 地址填写 `/api`。该模式直接连接本机服务，不创建 SSH 隧道。

连接器不会修改小智或 StackChan 固件，停止连接后设备保持原有配置。

## 如何判断整条链路正常

主窗口的“连接验收”把状态分成四层：

- `OrangeVC 平台`：显示“接口正常”才表示网站地址、设备令牌和只读接口均可用。
- `小智 MCP`：显示“已连接”才表示 WSS 已建立，不只是本地进程已经启动。
- `工具发现`：显示“已发现 4/4”才表示小智已读取全部 OrangeVC MCP 工具。
- `最近真实调用`：显示工具和时间才表示小智确实发起过调用；“从未调用”不代表
  网络失败，只表示设备模型还没有选择 OrangeVC 工具。

MCP 握手中的服务 ID、产品名称、工具名称和用户界面均统一使用 OrangeVC。

点击“测试 OrangeVC”会执行一次不扣配额的只读配额查询。点击“查看完整诊断”
可查看 MCP 初始化、心跳、最近错误和运行目录。诊断状态只保存工具名和时间，
不保存语音内容、工具参数、Token、API Key 或带查询凭据的 WSS 地址。

推荐验收顺序：

1. 点击“测试 OrangeVC”，确认平台显示“接口正常”。
2. 连接后等待“小智 MCP”显示“已连接”。
3. 等待“工具发现”显示“已发现 4/4”。
4. 对小智说“可以使用 OrangeVC 平台了吗”，选择“查询配额”。
5. 确认“最近真实调用”出现“准备操作”和调用时间。

## 小智客户端配置

官方模式只接受：

```text
wss://api.xiaozhi.me/mcp/?token=...
```

完整地址包含凭据，应从小智后台复制并直接粘贴到连接器，不要提交到 Issue、
聊天记录或配置文件。其他兼容服务必须主动勾选“使用自定义小智兼容服务”，
并自行确认服务可信。

## StackChan 示例

官方 CoreS3 成品版保持原固件和小智配置即可。连接器运行在用户电脑，通过小智
MCP 与设备交互，不要求为 OrangeVC 刷机。设备显示能力取决于当前固件对
`displayText` 和 `displayOptions` 的支持。

## OrangeVC 连接

公网地址必须使用 HTTPS；HTTP 只允许 `localhost`、`127.0.0.1` 和 `::1`。
OrangeVC 服务端不在本仓库中。公开协议见
[平台适配器开发文档](docs/platform-adapters.md)。

维护者本地联调示例：

```powershell
python -m orangevc_xiaozhi_connector configure-orangevc `
  --base-url http://127.0.0.1:8080/api `
  --code ABCD2345 `
  --device-name "开发测试设备"
python -m orangevc_xiaozhi_connector doctor
python -m orangevc_xiaozhi_connector run --agent fake --backend remote
```

## 模型辅助识别

标准菜单和多轮流程无需模型。只有本地规则无法识别时，才会调用用户主动配置的
OpenAI 兼容接口。模型 API Key 必须测试成功后才能启用，并且只保存在操作系统
凭据库中。

## 自定义设备和平台

扩展层分为：

- `DeviceTransport`：设备连接、MCP 消息、重连和心跳。
- `PlatformAdapter`：绑定、准备、确认、状态和取消。
- `WorkflowProvider`：菜单、多轮提问、参数校验、朗读和显示选项。

参考：

- [架构说明](docs/architecture.md)
- [设备传输开发](docs/device-transports.md)
- [平台适配器开发](docs/platform-adapters.md)
- [自定义设备示例](examples/custom_device.py)
- [自定义平台示例](examples/custom_platform.py)
- [模拟平台](examples/mock_platform_server.py)

平台响应至少会被规范化为：

```json
{
  "status": "SUCCEEDED",
  "spokenMessage": "操作已经完成",
  "displayText": "操作已经完成",
  "displayOptions": [],
  "needsConfirmation": false,
  "taskId": ""
}
```

## 开发

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m orangevc_xiaozhi_connector demo `
  --agent fake --instruction "我的配额还有多少"
```

命令、包名、启动脚本和 MCP 服务标识均使用 OrangeVC 命名。

## 安全

- 小智 WSS、OrangeVC Device Token 和模型 API Key 只存系统凭据库。
- `settings.json` 只保存非敏感设置。
- 日志会脱敏 Authorization、Token、绑定码、API Key 和 URL 查询凭据。
- “安全与诊断”页面只显示是否配置，不显示凭据内容。
- `clear-all` 会清理新版和旧版凭据：

```powershell
orangevc-connector-cli clear-all
```

请不要在公开 Issue 中粘贴凭据。漏洞报告方式见 [SECURITY.md](SECURITY.md)。

## 故障排查

- 首次启动失败：确认 `python --version` 为 3.11+，并检查依赖下载网络。
- 小智返回 401：MCP 地址中的 Token 已失效，需要在小智后台重新生成。
- OrangeVC 授权无效：在网页端重新生成绑定码并绑定。
- 一直重连：检查电脑网络、小智服务状态、系统时间和代理。
- `new version failed`：通常是设备固件版本检查失败，与 OrangeVC MCP 工具注册是两条链路。
- 任务生成中：连接器会持续查询；完成后应主动朗读 `spokenMessage`。

## 参与贡献

提交改动前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 和
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。本项目采用
[Apache License 2.0](LICENSE)，许可证不授予 OrangeVC 商标使用权。
