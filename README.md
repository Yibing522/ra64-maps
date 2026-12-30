# RA64 自定义地图仓库（GitHub 直连自动拉取源）

这是 **红警64跨平台版（macOS / iOS / iPadOS / Windows）** 的独立地图分发仓库。
直接放平文件（**无需手动打包 zip**），四端客户端会按 `manifest.json` 的逐文件 `sha256` 增量拉取并自动校验更新。

## 目录结构

```text
ra64_maps/
├── manifest.json       # 由 publish.py 自动生成，四端客户端读取此索引
├── publish.py          # 一键校验并生成 manifest.json
└── maps/
    └── <地图目录ID>/
        ├── <slug>_blueprint.json
        ├── <slug>_light_and_height_map.tga   (32-bit BGRA)
        ├── <slug>_collision_map.tga          (8-bit 调色板)
        ├── <slug>_minimap.png                (PNG 小地图)
        └── <slug>_tilemap.xTiledMap          (真实地表瓦片与翻转标记)
```

## 添加并发布新地图（3 步）

1. 把准备好的地图文件夹 `<slug>/`（来自地图工坊导出 `red_alert_64/assets/levels/<slug>/`）直接拷贝到本仓库的 `maps/` 下。
2. 在本仓库根目录运行：
   ```bash
   python3 publish.py
   ```
   如需先检查格式而不写文件，可加 `--dry-run`。
3. 提交并推送到你的 GitHub 仓库：
   ```bash
   git init   # 首次执行
   git add .
   git commit -m "maps: add new map"
   git branch -M main
   git remote add origin https://github.com/<你的用户名>/<你的仓库名>.git
   git push -u origin main
   ```

## 配置四端拉取地址

在 GitHub 推送完成后，拿到两个地址（主用 Raw + 国内备用 jsDelivr）：

- `https://raw.githubusercontent.com/<你的用户名>/<你的仓库名>/main/manifest.json`
- `https://cdn.jsdelivr.net/gh/<你的用户名>/<你的仓库名>@main/manifest.json`

无需重编游戏即可通过各端用户可写目录中的 `custom_maps_config.json` 立即切换地址：

| 平台 | `custom_maps_config.json` 路径 |
| :--- | :--- |
| **macOS** | `~/Library/Application Support/RA64/CustomLevels/custom_maps_config.json` |
| **iOS / iPadOS** | 「文件」App → 我的 iPhone/iPad → 红警64跨平台版 → `CustomLevels/custom_maps_config.json` |
| **Windows** | `RedAlert64.exe` 同级 `CustomLevels/custom_maps_config.json` |

（也可直接告诉我仓库地址，我帮你写进三端默认配置。）
