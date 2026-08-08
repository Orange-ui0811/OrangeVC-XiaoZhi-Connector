# Security Policy

## Official distribution channels

唯一官方源代码仓库为：

https://github.com/Orange-ui0811/OrangeVC-XiaoZhi-Connector

官方二进制文件和压缩包仅通过以下页面发布：

https://github.com/Orange-ui0811/OrangeVC-XiaoZhi-Connector/releases

来自 Fork、第三方仓库、网盘、群文件或其他下载站的版本均属于非官方分发，
不在本项目安全支持范围内。报告问题时请同时提供版本标签、Git commit 和下载来源，
但不要提交任何真实凭据或用户数据。

## Supported versions

当前仅维护最新的 `0.3.x` 版本。旧 `0.2.x` 兼容入口只用于迁移。

## Reporting a vulnerability

请不要创建公开 Issue，也不要附带真实 Token、API Key、私钥、绑定码或用户数据。
请通过项目维护者在仓库安全页面公布的私密报告渠道提交：

- 影响版本和运行环境
- 可复现步骤
- 可能影响
- 已做的临时缓解

维护者确认后会协调修复、测试和披露。凭据疑似泄露时，应先在对应服务中撤销并
重新生成，而不是等待代码修复。

## Security boundaries

连接器在用户电脑运行，用户负责信任本机、设备服务、模型服务和平台地址。
自定义 WSS 或平台适配器拥有与其实现相符的网络权限，安装前应审查源码。
