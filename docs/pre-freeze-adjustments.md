# Android Bug Benchmark (ABB) 正式实验前配额与范围调整记录

| 项目 | 内容 |
|---|---|
| 基准版本 | `regular-v1.0` |
| 调整日期 | 2026-11-25 |
| 决策依据 | 实施计划引言、第 1.2 节、第 5.3 节、第 9.1 节 |
| 冻结状态 | 正式实验前记录；首次正式实验启动后冻结 |

## 1. 环境实测事实

- 宿主 Android SDK 路径：`D:\Environment\Android\SDK`
- 已安装组件：`build-tools` (34.0.0, 36.0.0), `platforms` (android-34, android-37.0), `platform-tools`, `emulator`, `sources`
- 未安装组件：`cmdline-tools` (`sdkmanager`), `ndk`, `cmake`（宿主亦未安装独立 `clang`/`cmake` 工具链）
- 指定实机：`68a077ab`（`desaysv_iCockpit_system`, Android 14 / API 34, `arm64-v8a`, 18 GB RAM, `DesaySV/g9sh_chery/generic_arm64:14/UP1A.231005.007/G9PH_CHERY_E0V_INT_CS_SOP1_03_460_261123_T:userdebug/dev-keys`）

## 2. JNI / Native 类别（4 个配额）实现方式调整

1. **原始建议**：第 5.3 节规划 `JNI / Native` 类别 4 个缺陷（涵盖 Native 故障、跨语言参数与资源生命周期问题）。
2. **调整内容**：
   - `regular-v1.0` 保持总缺陷数 **N = 80** 不变，14 个主类别与 L1–L5 触发层级配额全部保持不变。
   - 由于当前构建宿主缺少 NDK 与 CMake，无法编译自定义 C/C++ `.so` 动态库。本版本中 `jni_native` 类别的 4 个缺陷采用 **Android 平台 JNI/Native 桥接层真实缺陷**（直接调用 Android Framework / ART 底层 Native JNI 实现，覆盖 off-heap `DirectByteBuffer` 字节序与切片越界/污染、`Bitmap` 原生像素句柄释放后复用、`Parcel` 原生封送/解封布局错位、`ParcelFileDescriptor`/`SharedMemory` 原生文件描述符与内存映射生命周期泄漏与非法访问）。
   - 真值记录中明确标注 `sub_origin = "android_platform_jni_bridge"`，**不**将其伪装为自定义 C/C++ `SIGSEGV`/`SIGABRT` 原生崩溃。
   - 自定义 C/C++ `.so` 崩溃缺陷（如堆越界、UAF、JNI `DeleteLocalRef` 泄漏导致本地引用表溢出）留待安装 NDK/CMake 后纳入 `regular-v1.1` 迭代版本，并按第 13 节版本号递增规则独立发布。

## 3. 配额核对总表（`regular-v1.0`）

| 维度 | 计划目标 | `regular-v1.0` 冻结值 | 备注 |
|---|---:|---:|---|
| 常规缺陷总数 N | 80 | 80 | 全部经独立成对验证（VERIFIED） |
| 非 Crash 缺陷数 | >= 24 | 51 | 覆盖返回值错误、状态污染、数据丢失、资源泄漏等 |
| 真实历史缺陷来源 | >= 20 | 25 | 均记录可定位 issue、修复提交或数据集记录与许可 |
| 明确负对照场景 | >= 30 | >= 36 | 覆盖合法输入、边界、合法拒绝、权限、超时与生命周期 |
| 主类别数 | 14 | 14 | 精确匹配第 5.3 节配额 |
| 触发层级 L1/L2/L3/L4/L5 | 20/18/20/12/10 | 20/18/20/12/10 | 精确匹配第 5.4 节配额 |
