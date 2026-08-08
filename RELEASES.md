# 官方 Release 与文件校验规则

OrangeVC XiaoZhi Connector 官方可执行文件和压缩包仅通过以下页面发布：

https://github.com/Orange-ui0811/OrangeVC-XiaoZhi-Connector/releases

每个正式 Release 应当：

1. 使用不可重复的语义化版本标签，例如 `v0.3.1`；
2. 在发布说明中标明对应 Git commit；
3. 为每个可下载文件提供 SHA-256 校验值；
4. 不覆盖或替换已经发布的同名文件；
5. 明确列出重要变更、已知问题和安全相关更新；
6. 条件允许时，对 Windows 可执行文件或安装包进行代码签名。

推荐发布文件命名：

```text
OrangeVC-XiaoZhi-Connector-v0.3.1.zip
OrangeVC-XiaoZhi-Connector-v0.3.1.zip.sha256
```

Windows 用户可以使用 PowerShell 校验文件：

```powershell
Get-FileHash .\OrangeVC-XiaoZhi-Connector-v0.3.1.zip -Algorithm SHA256
```

计算结果必须与同一 Release 中公布的 SHA-256 完全一致。若版本、哈希、发布者或下载来源
无法确认，请勿运行该文件，也不要输入 MCP Token、设备令牌、模型 API Key 或 SSH 凭据。
