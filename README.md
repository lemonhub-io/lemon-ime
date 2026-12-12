# 青柠输入法

面向 Zorin OS 17 和 18 的离线中文输入法。基于 [Fcitx5 Rime](https://github.com/fcitx/fcitx5-rime) 和 [雾凇拼音](https://github.com/iDvel/rime-ice)，沿用整句输入、中英混输、拼写纠错、拆字反查和 Rime 本地学习。提供青柠全拼、小鹤双拼、自然码双拼三套方案。

## 安装

从 [GitHub Releases](https://github.com/lemonhub-io/lemon-ime/releases/latest) 下载 `lemon-ime_0.1.10_all.deb`，然后在软件安装器打开，选择安装。也可以在下载目录直接运行以下命令。

```bash
sudo apt install ./lemon-ime_0.1.10_all.deb
```

1. 从应用菜单打开 **青柠输入法**，点 **启用系统输入**，注销并重新登录。这样切换到 Rime 后，其他应用也会沿用输入状态。
2. 登录后再次打开青柠，点 **应用设置** 并等待首次词库部署完成。
3. 在文本编辑器里按 Fcitx5 的切换键（默认 `Ctrl+空格`）进入 Rime。按 `F4` 选取青柠方案。输入 `nihao` 应看到候选，按空格上屏，再按退格应删掉最后一个字。
4. GNOME Wayland 下，设置页底部会分别检查系统输入通道和候选面板。启用系统输入时会配置候选面板，原版 Input Method Panel 已启用时会继续使用原版。Xorg 使用 Fcitx5 经典候选窗。

安装完成后才会出现应用菜单图标。只选择运行 `.deb` 不会安装软件包。

设置按用户保存。输入内容、词频和短语均在本机处理。第一次应用会为已有的 `default.custom.yaml` 留一份 `.before-lemon` 备份，原有输入方案和用户词库仍可使用。

### 其他应用没有候选窗

在 Zorin OS 17 Lite 升级后，注销并重新登录即可加载新增的 X11 模块。打开青柠点 **应用设置** 即可更新 Brave 和已安装网页应用的菜单及桌面启动项。随后完全退出并重新打开 Brave，使设置生效。

如果设置页提示候选面板未连接，点击 **启用** 并重新登录。已有输入框要关闭并重新打开，才能读取登录后的输入设置。若只在某个浏览器或 Electron 应用里失效，请先用系统文本编辑器确认，再按该应用的显示后端检查。[Fcitx Wayland 应用支持](https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland/en)

### 安装报错

- `Unsupported file` 时，确认当前目录里有完整下载的安装包。命令里的文件名须和磁盘上的文件一致。
- `dpkg was interrupted` 时，先运行 `sudo dpkg --configure -a` 完成上次配置。若这一步明确显示 `libgcc-s1:amd64` 比 `libgcc-s1:i386` 旧，可从已配置的发行版仓库下载与 i386 同版本的 amd64 包，然后继续配置。

  ```bash
  (
    target=$(dpkg-query -W -f='${Version}' libgcc-s1:i386) &&
    repair_dir=$(mktemp -d) &&
    cd "$repair_dir" &&
    apt-get download "libgcc-s1:amd64=$target" &&
    sudo dpkg -i ./libgcc-s1_*_amd64.deb &&
    sudo dpkg --configure -a
  )
  ```

  下载失败时先核对软件源与候选版本，避免混装其他发行版的基础库。上次配置完成后再安装青柠。

Zorin OS 17 的 Rime 保留拼音、快捷短语和 `zz` 工具。依赖较新 Lua 接口的雾凇附加滤镜在该系统停用。经典候选窗的跟随系统配色在应用设置时读取。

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
