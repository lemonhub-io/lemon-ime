# 青柠输入法

面向 Zorin OS 18 的离线中文输入法。基于 [Fcitx5 Rime](https://github.com/fcitx/fcitx5-rime) 和 [雾凇拼音](https://github.com/iDvel/rime-ice)，沿用整句输入、中英混输、拼写纠错、拆字反查和 Rime 本地学习。提供青柠全拼、小鹤双拼、自然码双拼三套方案。

## 安装

从 [GitHub Releases](https://github.com/lemonhub-io/lemon-ime/releases/latest) 下载 `lemon-ime_0.1.0_all.deb`，然后在软件安装器打开，或运行：

```bash
sudo apt install ./lemon-ime_0.1.0_all.deb
```

1. 从应用菜单打开 **青柠输入法**，点 **应用设置**。
2. 首次使用 Fcitx5 时点 **选用 Fcitx5**，注销并重新登录。登录后再打开青柠，点 **应用设置** 将 Rime 加入当前 Fcitx5 输入组。
3. 等待 Rime 完成首次词库部署，然后在输入框按 Fcitx5 的切换键（默认 `Ctrl+空格`）进入 Rime。按 `F4` 选取青柠方案。原有 Rime 用户可能会直接恢复为上一次使用的方案。
4. GNOME Wayland 下在青柠设置中点 **启用**候选窗。若已启用原版 Input Method Panel，先在扩展管理器停用它。Xorg 使用 Fcitx5 经典候选窗。Wayland 原生应用的平台限制见 [Fcitx 文档](https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland/en)。

设置按用户保存。输入内容、词频和短语均在本机处理。第一次应用会为已有的 `default.custom.yaml` 留一份 `.before-lemon` 备份，原有输入方案和用户词库仍可使用。

## 输入

| 输入 | 用途 |
| --- | --- |
| `F4` | 切换方案和简繁选项 |
| `zz` | 查看内置快捷工具 |
| `zzdate` / `zztime` / `zzweek` | 日期、时间、星期 |
| `zziso` | 本地时间和 UTC 时间 |
| `zzuni4e2d` | 按 Unicode 码点输入字符 |
| `zzunit2.5km` / `zzunit-10c` | 长度、重量和温度换算 |
| `uU` 后跟部件拼音 | 拆字反查 |

在 **短语** 页可维护常用回复、地址或术语。编码使用 2 至 32 个小写字母，`zz` 开头的编码保留给工具。同一编码可以对应多条内容。

## 构建

Zorin OS 18 或 Ubuntu 24.04 下安装 `git`、`python3-yaml`、`python3-pil`、`libglib2.0-bin` 和 `dpkg-dev`，然后运行：

```bash
./packaging/build.sh
```

产物位于 `dist/`。构建脚本按固定提交获取雾凇拼音与 [GNOME Kimpanel](https://github.com/wengxt/gnome-shell-extension-kimpanel)，并应用本项目的方案与候选窗修改。已有上游 Git 仓库时可通过 `LEMON_RIME_ICE_SOURCE`、`LEMON_KIMPANEL_SOURCE` 指定本地路径。

GitHub Actions 在推送版本标签后构建并发布安装包。发布页的源代码包含青柠的构建脚本和修改，`upstream-source.tar.gz` 附件包含构建所用的上游源代码。

原创部分采用 GPL-3.0-or-later。雾凇拼音与 GNOME Kimpanel 保留其上游许可，详见 `packaging/copyright`。
