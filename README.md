# 阿里云 ECS 定时启停调度器

一个常驻运行的 ECS 定时启停工具。程序按照 `config.yaml` 中的 cron 计划检查实例
状态，并在条件满足时自动启动或停止实例，适合需要按业务时段控制 ECS 运行成本的
场景。

## 适用场景

- 电商、办公系统、开发测试环境等只在固定时段运行的服务。
- 夜间、周末或非营业时间主动停机，减少 ECS 计算资源费用。
- 抢占式（Spot）实例在非业务时段停止，在业务时段内按分钟检查；实例因容量回收
  停止后，可在下一次计划任务中再次尝试启动。
- 需要在多个地域管理多台实例，并希望统一配置启停时间的场景。

## 工作方式

- 每个任务分别配置启动 cron 和停止 cron。
- 启动前查询实例状态，仅当状态为 `Stopped` 时提交启动请求。
- 停止前查询实例状态，仅当状态为 `Running` 时提交停止请求。
- 其他状态会跳过；启停请求后不会立即轮询状态，也不会自动重试。
- 下一次 cron 计划到期时会重新检查状态并执行对应动作。

## 前置准备

### 1. 创建 RAM 用户和 AccessKey

1. 登录阿里云 RAM 控制台。
2. 在“身份管理 > 用户”中创建 RAM 用户，并允许该用户使用 OpenAPI 访问阿里云。
3. 创建 AccessKey，并妥善保存 AccessKey ID 和 AccessKey Secret。
4. 不要使用主账号 AccessKey，也不要将 Secret 提交到 Git 或写入 `config.yaml`。

### 2. 创建自定义权限策略

在 RAM 控制台进入“权限管理 > 权限策略”，创建自定义权限策略并使用脚本编辑，
粘贴以下内容：

```json
{
  "Version": "1",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ecs:DescribeInstanceStatus",
        "ecs:StartInstance",
        "ecs:StartInstances",
        "ecs:StopInstance",
        "ecs:StopInstances"
      ],
      "Resource": "*"
    }
  ]
}
```

策略创建完成后，将该策略授权给前面创建的 RAM 用户。

> 示例策略将 `Resource` 设置为 `*`。生产环境建议按需限制到指定地域或实例 ARN，
> 并定期审查授权范围。

### 3. 配置环境变量

程序从环境变量读取 AccessKey：

```bash
export ALIBABA_CLOUD_ACCESS_KEY_ID="your-access-key-id"
export ALIBABA_CLOUD_ACCESS_KEY_SECRET="your-access-key-secret"
```

使用 Docker Compose 时，也可以在项目目录创建 `.env` 文件。

## Docker Compose 使用步骤

### 步骤 1：准备环境变量

```bash
cp .env.example .env
chmod 600 .env
```

编辑 `.env`，填入 RAM 用户的 AccessKey。`.env` 已被 `.gitignore` 忽略，请勿提交。

### 步骤 2：修改实例配置

编辑 `config.yaml`，将示例任务中的 `region_id`、`instance_id`、`name` 和 cron
时间替换为实际信息。仓库中的实例 ID 均为占位值。

### 步骤 3：构建并启动

```bash
docker compose up -d --build
```

Compose 会将 `config.yaml` 以只读方式挂载到容器，并使用名为 `scheduler-logs`
的 Docker volume 保存日志文件。

如果 Docker 构建环境无法通过默认 bridge 网络访问 PyPI，可以为 Docker 配置代理，
或先使用宿主机网络构建镜像：

```bash
docker build --network host -t aliyun-ecs-scheduler:latest .
docker compose up -d --no-build
```

### 步骤 4：查看运行状态和日志

```bash
docker compose ps
docker compose logs -f aliyun-ecs-scheduler
```

查看容器内的日志文件：

```bash
docker compose exec aliyun-ecs-scheduler tail -f /app/logs/app.log
```

修改 `config.yaml` 后重启服务即可加载新配置：

```bash
docker compose restart aliyun-ecs-scheduler
```

### 步骤 5：停止服务

```bash
docker compose down
```

如需同时删除日志 volume，可执行 `docker compose down -v`。该操作会删除历史日志。

## 本地运行

要求 Python 3.11 或更高版本。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export ALIBABA_CLOUD_ACCESS_KEY_ID="your-access-key-id"
export ALIBABA_CLOUD_ACCESS_KEY_SECRET="your-access-key-secret"
.venv/bin/python aliyun-ecs-scheduler.py
```

也可以通过 `-c` 或 `--config` 指定其他配置文件：

```bash
.venv/bin/python aliyun-ecs-scheduler.py -c ./config.prod.yaml
.venv/bin/python aliyun-ecs-scheduler.py --config /path/to/config.yaml
```

程序会常驻运行。收到 `Ctrl+C` 或 `SIGTERM` 后会正常关闭调度器。

## 配置示例

```yaml
# 从环境变量读取阿里云访问参数
aliyun:
  access_key_id: ${ALIBABA_CLOUD_ACCESS_KEY_ID}
  access_key_secret: ${ALIBABA_CLOUD_ACCESS_KEY_SECRET}

# cron 和日志使用该时区
timezone: Asia/Shanghai

logging:
  level: info # debug / info / warn / error / critical
  output: both # console / file / both
  log_file: ./logs/app.log # 相对路径以 config.yaml 所在目录为基准
  max_age: 30 # 日志保留天数

tasks:
  # 上海地域示例：业务时段每分钟检查，适合抢占式实例被停止后重新拉起
  - name: ecs-shanghai-example
    enabled: true
    region_id: cn-shanghai
    instance_id: i-xxxxxxxxxxxxxxxxxxxx # 请替换为实际实例 ID
    start:
      enabled: true
      cron: "0 * 8-22 * * *" # 8-22 点期间每分钟检查并尝试启动
    stop:
      enabled: true
      cron: "0 0 23 * * *" # 每天 23:00 停止
      force: false # 是否强制停止
      mode: StopCharging # StopCharging / KeepCharging

  # 深圳地域示例
  - name: ecs-shenzhen-example
    enabled: true
    region_id: cn-shenzhen
    instance_id: i-yyyyyyyyyyyyyyyyyyyy # 请替换为实际实例 ID
    start:
      enabled: true
      cron: "0 * 9-23 * * *" # 9-23 点期间每分钟检查并尝试启动
    stop:
      enabled: true
      cron: "0 0 0 * * *" # 每天 00:00 停止
      force: false
      mode: StopCharging
```

### 配置字段说明

- `region_id` 示例使用上海 `cn-shanghai` 和深圳 `cn-shenzhen`，请按实际地域修改。
- `instance_id` 必须替换为 ECS 控制台中显示的真实实例 ID。
- 六段 cron 顺序为 `秒 分 时 日 月 周`；也支持五段表达式，秒默认为 `0`。
- 星期字段遵循 APScheduler 规则，数字 `0` 表示周一，`6` 表示周日。
- `mode: StopCharging` 通常用于节省停机期间的费用；`KeepCharging` 会保留收费模式。
- `force: false` 表示正常关机，建议保持默认，避免影响业务数据。

## 日志与安全

- `logging.output` 支持 `console`、`file` 和 `both`。
- 日志文件默认写入 `./logs/app.log`，并按天轮转，保留 `max_age` 天。
- AccessKey Secret、请求签名和 `Authorization` 不会写入日志。
- 建议使用独立 RAM 用户、最小权限策略，并定期轮换 AccessKey。

## 测试

```bash
.venv/bin/python -m unittest discover -s tests -v
```

测试覆盖配置解析、cron 解析、API 参数、状态前置检查，以及
“不轮询、不重试”的行为。

## 文件结构

```text
aliyun-ecs-scheduler.py  应用入口
Dockerfile               Python 3.12 Alpine 镜像
docker-compose.yml       Docker Compose 服务定义
ecs_scheduler/           配置、客户端、状态检查和调度逻辑
tests/                   单元测试
config.yaml              实例及日志配置
```

## License

本项目采用 [MIT License](LICENSE)。
