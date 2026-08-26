# 数据获取与署名

本仓库不再分发公开数据集拷贝，训练复现请自行获取：

| 数据集 | 来源 | 许可 | 用途 |
|---|---|---|---|
| aquatest DataSetNew_with_newMale | https://universe.roboflow.com/aquatest/datasetnew_with_newmale | CC BY 4.0 | 整体框补标后做外观先验（22,115 张，去重后 2,709） |
| Crayfish (kmpgg) | https://universe.roboflow.com/crayfish-kmpgg/crayfish-4bvu4 | CC BY 4.0 | 俯拍整体框 |
| UDEEP | Zenodo record 10207949（arXiv 2401.06157） | 以 Zenodo 页面为准 | 水下域 |
| 公开视频帧 | 清单见 docs/video_sources.md | 各视频作者所有，仅抽帧训练用，不再分发 | 侧拍域 |

现场图像与标注（data/samples、data/labels、docs/story_assets）已获数据所有方同意发布，许可见 NOTICE-WEIGHTS.md。
流水线复现步骤见 README 与 docs/PLAN.md。
