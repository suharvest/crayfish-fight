# box_audit 绿框标注质量人工复核

逐张查看 `data/box_audit/` 下 36 张图的绿色标注框后判定，明细见 `review_pi_boxes.jsonl`。

## 来源 x verdict 交叉计数

| 来源 | tight | loose | huge | miss | bad_other | 合计 |
|---|---|---|---|---|---|---|
| aquatest | 0 | 1 | 0 | 0 | 7 | 8 |
| kmpgg | 3 | 0 | 0 | 0 | 0 | 3 |
| sideview | 3 | 3 | 1 | 0 | 3 | 10 |
| site | 1 | 0 | 0 | 0 | 3 | 4 |
| udeep | 0 | 1 | 2 | 0 | 8 | 11 |
| **合计** | 7 | 5 | 3 | 0 | 21 | 36 |

## 各 verdict 图片清单

### tight（7）

- `site_recamera_20260823_171301_shot_0110_171457_618160.jpg`
- `sv_MG2cB7sMlGQ_338.jpg`
- `sv_qVwmJY5_Tjw_332.jpg`
- `sv_qVwmJY5_Tjw_343.jpg`
- `v0_kmpgg_IMG_407_jpg.rf.227de7915bd7f4431230f770650329f3.jpg`
- `v0_kmpgg_IMG_731_jpg.rf.eeb35f444638c0ea0907378204203d3f.jpg`
- `v0_kmpgg_IMG_849_jpg.rf.8cac20d2b6e79d65609ccbeccf2271df.jpg`

### loose（5）

- `sv_z882IGOStBw_263.jpg`
- `sv_z882IGOStBw_77.jpg`
- `sv_z882IGOStBw_84.jpg`
- `v0_aquatest_new_female2074_jpg.rf.11c6c393e519817478202fb9d81e3313.jpg`
- `v0_udeep_How-to-identify-Signal-Crayfish_mp4-60_jpg.rf.14850558b4669d4c6ea1f15121596067.jpg`

### huge（3）

- `sv_k5AbGpVael0_409.jpg`
- `v0_udeep_Incredible-Footage-of-a-Moulting-Crayfish_mp4-62_jpg.rf.46b5c21d08c0db5842f667c20c2b10e1.jpg`
- `v0_udeep_Incredible-Footage-of-a-Moulting-Crayfish_mp4-70_jpg.rf.154333bbacb883adf5ab1fb6043884fc.jpg`

### miss（0）


### bad_other（21）

- `site_recamera_20260823_163913_shot_0004_163921_931180.jpg`
- `site_recamera_20260823_164535_shot_0286_165026_510494.jpg`
- `site_recamera_20260823_171301_shot_0207_171634_619986.jpg`
- `sv_MG2cB7sMlGQ_10.jpg`
- `sv__lw7Ke-zxpI_579.jpg`
- `sv_z882IGOStBw_133.jpg`
- `v0_aquatest_New_female_21201_jpg.rf.853a26b9466d081c14eb5de28865a01c.jpg`
- `v0_aquatest_female_817_jpg.rf.d8f29d54bdd4ec6f4a162e2f02d9af1b.jpg`
- `v0_aquatest_new_female1219_jpg.rf.135336aa799d5506322a9840c944cd79.jpg`
- `v0_aquatest_new_female3064_jpg.rf.9f6c978fc21e4b157f2390ea3626f6ac.jpg`
- `v0_aquatest_new_female3528_jpg.rf.7a3cb8e033eb98dbf79986ccab1e4e78.jpg`
- `v0_aquatest_new_female376_jpg.rf.20e948846ecc078509cb91e9d88adeb1.jpg`
- `v0_aquatest_new_male1426_jpg.rf.178dc1164f3c09887055a3903e836c2d.jpg`
- `v0_udeep_How-to-identify-Signal-Crayfish_mp4-86_jpg.rf.0e3913b482f16e71e54c4934d2155500.jpg`
- `v0_udeep_Incredible-Footage-of-a-Moulting-Crayfish_mp4-15_jpg.rf.2cfdfdf270f67f646cde073c9d01c1e2.jpg`
- `v0_udeep_Signal-Crayfish-has-become-a-plague-in-Britain_mp4-100_jpg.rf.0f62b9421b5f28340c4cadad74af6e2c.jpg`
- `v0_udeep_The-Crayfish-Conundrum-PT_1-Signal-Crayfish-in-the-U_K_mp4-126_jpg.rf.494d155889d3268baa1788adbfe37e0a.jpg`
- `v0_udeep_The-Crayfish-Conundrum-PT_1-Signal-Crayfish-in-the-U_K_mp4-12_jpg.rf.5d0bddb1d343507aa6a3f33e19a51ca9.jpg`
- `v0_udeep_The-Crayfish-Conundrum-PT_1-Signal-Crayfish-in-the-U_K_mp4-180_jpg.rf.01d6b3b7bcef38c55aab9ce8f8b464c3.jpg`
- `v0_udeep_video_001_0018_png.rf.d7353c6bc5e11cb7d49b2ade0075801f.jpg`
- `v0_udeep_video_001_0040_png.rf.6700f512152db68f545300346f307e19.jpg`
