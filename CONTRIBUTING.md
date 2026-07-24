# Contributing

感谢你改进 OrangeVC 小智连接器。

## 开发流程

1. Fork 仓库并从 `main` 创建功能分支。
2. 使用 Python 3.11 或更高版本创建虚拟环境。
3. 安装项目：`python -m pip install -e .`。
4. 修改应保持设备传输、平台适配和语音流程之间的边界。
5. 新功能必须补测试，并运行 `python -m unittest discover -s tests -v`。
6. 提交前检查源码和发行包不含 Token、API Key、私钥、个人路径和生产地址。

## Pull Request

PR 请说明问题、方案、兼容影响、测试结果和安全影响。新增适配器应提供最小示例，
不得把真实凭据写入测试。涉及协议变化时，请先开 Issue 讨论。

贡献默认按 Apache-2.0 许可提交。OrangeVC 名称和视觉标识不随代码许可授权。
