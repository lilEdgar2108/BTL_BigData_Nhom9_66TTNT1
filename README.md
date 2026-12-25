# Phân cụm Điện thoại Di động — BTL Môn Quản lý Dữ liệu Lớn (Nhóm 9)

> **Thành viên nhóm mới clone về?** Đọc trước file hướng dẫn chi tiết từng bước (chạy full + vibe-code giao diện Streamlit bằng Claude / Antigravity): **[`BaoCaoBTL/HUONG_DAN_THANH_VIEN_NHOM.md`](BaoCaoBTL/HUONG_DAN_THANH_VIEN_NHOM.md)**.

Dự án thực hiện **phân cụm 954 mẫu điện thoại di động** thành **4 phân khúc** bằng quy trình Big Data đầy đủ **100% thuần Windows** (không dùng WSL2, không dùng Docker):

**`CSV gốc (980)` → `Python làm sạch (954)` → `MongoDB` → `Min-Max Scaling & HDFS` → `Hadoop MapReduce K-Means (Java 11)` → `MongoDB` → `Biểu đồ 300 DPI & Web Streamlit`**

---

## 1. Cấu trúc thư mục dự án

```text
PhanCumDienThoai_BigData_BTLNhom9/
├── app.py                        # Web Dashboard Streamlit (4 tab tiếng Việt)
├── start_web.bat                 # 1 cú click mở Web Streamlit (dùng khi thuyết trình)
├── restore_data.bat              # 1 cú click nạp snapshot MongoDB (không cần Hadoop)
├── run_all.bat                   # 1 cú click chạy lại toàn bộ pipeline Bước 1 -> 5
├── requirements.txt              # Danh sách thư viện Python cần cài
├── README.md                     # Tài liệu hướng dẫn sử dụng (file này)
├── PROJECT_CONTEXT.md            # Ghi chép kỹ thuật quá trình dựng dự án
├── BaoCaoBTL/
│   ├── BaoCao_BTL_Nhom09_MongoDB_KMeans.docx   # Báo cáo Word chuẩn TLU
│   ├── BaoCao_Demo_Nhom09_MongoDB_Hadoop.docx  # Báo cáo demo bản in A4 thuần đen
│   ├── HUONG_DAN_THANH_VIEN_NHOM.md            # Hướng dẫn cài đặt & vibe-code UI
│   ├── Huong_dan_trinh_bay_DATN_TLU.docx       # Quy chuẩn trình bày TLU
│   └── logo-small.png                          # Logo TLU dùng cho bìa báo cáo
├── data/
│   ├── smartphones_raw.csv       # Dataset gốc (980 mẫu)
│   ├── phones_normalized.txt     # 954 dòng đã chuẩn hóa Min-Max [0, 1] (đẩy lên HDFS)
│   ├── scaler_params.json        # Thông số Min/Max dùng giải chuẩn hóa & dự đoán
│   ├── cluster_summary.json      # Tổng hợp 4 cụm + metrics từ MongoDB
│   ├── kmeans_history.csv        # Lịch sử hội tụ SSE qua 20 vòng lặp MapReduce
│   └── mongo_snapshot/           # Snapshot MongoDB (smartphones.json, cluster_metadata.json)
├── mapreduce/
│   ├── src/kmeans/
│   │   ├── KMeansMapper.java     # Mapper: tính khoảng cách Euclid², tăng counter SSE
│   │   ├── KMeansCombiner.java   # Combiner: gộp tổng vector & đếm cục bộ
│   │   ├── KMeansReducer.java    # Reducer: tính lại tâm cụm mới
│   │   └── KMeansDriver.java     # Driver (ToolRunner): K-Means++, lặp hội tụ, gán nhãn cuối
│   ├── build_and_run.ps1         # Script biên dịch lại JAR bằng JDK 11 và chạy
│   └── kmeans.jar                # File JAR đã biên dịch sẵn bằng Java 11
├── scripts/
│   ├── 1_import_to_mongo.py      # Làm sạch CSV & import 954 document vào MongoDB
│   ├── 2_mongo_to_hdfs.py        # Đọc MongoDB -> chuẩn hóa Min-Max -> đẩy lên HDFS
│   ├── 3_hdfs_to_mongo.py        # Đọc kết quả HDFS -> cập nhật MongoDB & cluster_metadata
│   ├── 4_export_charts.py        # Xuất 5 biểu đồ PNG 300 DPI cho Báo cáo & Slide
│   ├── 5_generate_report.py      # Script sinh lại file báo cáo Word chuẩn TLU
│   ├── 6_generate_demo_report.py # Script sinh báo cáo demo bản in A4 thuần đen
│   └── mongo_snapshot.py         # Export/restore snapshot dữ liệu MongoDB
└── charts/
    ├── 1_elbow_method.png        # Biểu đồ Elbow (K=2..8) & Silhouette Score
    ├── 2_sse_convergence.png     # Đường hội tụ SSE qua 20 vòng lặp
    ├── 3_scatter_price_ram.png   # Phân tán Giá bán vs RAM (4 cụm + 4 tâm cụm)
    ├── 4_scatter_price_camera.png# Phân tán Giá bán vs Camera (4 cụm + 4 tâm cụm)
    └── 5_brand_distribution.png  # Quy mô phân khúc & Top 8 hãng điện thoại
```

---

## 2. Hướng dẫn cho thành viên nhóm khi chép sang laptop Windows khác

> Lưu ý: Nên đặt thư mục dự án ở đường dẫn ngắn, **không có dấu tiếng Việt và không có dấu cách** (ví dụ: `C:\PhanCumDienThoai_BigData_BTLNhom9`).

### Lộ trình A — Nhanh (Chỉ mở Web Dashboard để xem & thuyết trình, KHÔNG cần cài Hadoop)

1. **Cài Python 3.12** (tích chọn *Add python.exe to PATH*).
2. **Cài MongoDB Community Server** (cổng mặc định `27017`, Windows Service `MongoDB` ở trạng thái `Running`).
3. **Tạo lại `.venv`** (do `.venv` chép từ máy khác không dùng lại được đường dẫn Python cũ):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. **Nạp dữ liệu vào MongoDB máy mới** (chọn 1 trong 2 cách):
   - *Cách 1 (khuyên dùng nếu chỉ làm giao diện / xem web, không cần Hadoop):* nhấp đúp **`restore_data.bat`** (nạp sẵn 954 máy đã phân cụm từ `data/mongo_snapshot/`).
   - *Cách 2 (nếu đã cài Hadoop):* khởi động HDFS rồi chạy `run_all.bat`.
5. **Nhấp đúp `start_web.bat`** → trình duyệt mở **`http://localhost:8501`**.

### Lộ trình B — Đầy đủ (Chạy lại toàn bộ Hadoop MapReduce từ đầu)

1. Làm bước 1–3 của Lộ trình A.
2. Cài **OpenJDK 11** tại `C:\Java\jdk-11` (`JAVA_HOME = C:\Java\jdk-11`).
3. Cài **Hadoop 3.3.0** tại `C:\hadoop` (`HADOOP_HOME = C:\hadoop`, `HADOOP_MAPRED_HOME = C:\hadoop`, thêm `winutils.exe` & `hadoop.dll` cho Hadoop 3.3.0).
4. Cấu hình 5 file trong `C:\hadoop\etc\hadoop\` (`core-site.xml`, `hdfs-site.xml`, `yarn-site.xml`, `mapred-site.xml`, `hadoop-env.cmd`) và format NameNode lần đầu (`hdfs namenode -format`).
5. Khởi động HDFS (`start-dfs.cmd`).
6. Nhấp đúp **`run_all.bat`** để chạy tự động từ Bước 1 → Bước 5.
   - *Lưu ý:* `run_all.bat` mặc định chạy MapReduce bằng `-D mapreduce.framework.name=local` (vẫn chạy đầy đủ `KMeansMapper`, `KMeansCombiner`, `KMeansReducer`, `AssignMapper`, `AssignReducer` đọc/ghi trực tiếp trên HDFS thật `hdfs://localhost:9000`). Nếu muốn submit qua YARN khi `NodeManager` đang chạy, dùng `.\mapreduce\build_and_run.ps1 -UseYarn`.

---

## 3. Kết quả phân cụm đạt được (`K = 4`, Hadoop MapReduce Java 11)

- **Tổng số mẫu sạch:** `954` điện thoại (từ `980` dòng gốc)
- **Số vòng lặp hội tụ:** `20` (`max_shift = 0.000000`, `ε = 0.0001`)
- **Final SSE:** `47.059459` (giảm từ `94.754850` ở vòng 1)
- **Silhouette Score:** **`0.3391`** (cao hơn `scikit-learn` KMeans K=4: `0.3299`)

| Cụm | Phân khúc | Số mẫu | Tỷ lệ | Giá TB (VNĐ) | RAM | ROM | Pin | Camera | Top 3 hãng |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | Phổ thông - Giá rẻ | 318 | 33.3% | 3,763,112 | 3.8 GB | 72.5 GB | 4,808 mAh | 27.7 MP | Vivo, Xiaomi, Realme |
| 1 | Tầm trung - Đa năng | 485 | 50.8% | 7,912,374 | 7.2 GB | 138.7 GB | 4,860 mAh | 64.6 MP | Xiaomi, Samsung, Realme |
| 2 | Cận cao cấp - Hiệu năng cao | 88 | 9.2% | 19,470,491 | 12.4 GB | 277.8 GB | 4,854 mAh | 71.8 MP | Vivo, Oppo, Samsung |
| 3 | Cao cấp - Flagship | 63 | 6.6% | 32,491,300 | 7.5 GB | 304.8 GB | 4,041 mAh | 35.6 MP | Apple, Samsung, Oppo |

---

## 4. Hướng dẫn dùng file để viết Báo cáo Word & thiết kế Slide

- **5 ảnh chất lượng cao (300 DPI)** trong thư mục `charts\` (dán trực tiếp vào Word/PowerPoint không bị mờ):
  1. `charts\1_elbow_method.png` — Giải thích vì sao chọn `K = 4`.
  2. `charts\2_sse_convergence.png` — Minh chứng thuật toán MapReduce K-Means hội tụ ổn định.
  3. `charts\3_scatter_price_ram.png` — Minh họa tách biệt phân khúc theo Giá & RAM kèm 4 tâm cụm.
  4. `charts\4_scatter_price_camera.png` — Phân tích sự khác biệt Camera giữa Flagship và Tầm trung/Cận cao cấp.
  5. `charts\5_brand_distribution.png` — Thống kê quy mô và định vị hãng (Apple tập trung ở Flagship, Xiaomi/Realme mạnh ở Phổ thông & Tầm trung).
- **Số liệu chuẩn để trích dẫn:** `data\cluster_summary.json` và `data\kmeans_history.csv`.
- **Mã nguồn đưa vào Phụ lục báo cáo:**
  - `scripts\1_import_to_mongo.py`, `scripts\2_mongo_to_hdfs.py`, `scripts\3_hdfs_to_mongo.py`
  - `mapreduce\src\kmeans\*.java`
  - `app.py`
- **Demo trực tiếp khi thuyết trình:** Mở `start_web.bat`, trình diễn lần lượt Tab 1 (Tổng quan) → Tab 2 (Lọc trực tiếp MongoDB & xuất CSV) → Tab 3 (Nhập thử 1 điện thoại mới để dự đoán tức thì) → Tab 4 (Kiến trúc & thông số Hadoop).

---

## 5. Lệnh kiểm tra nhanh dữ liệu

```powershell
# Kiểm tra MongoDB
mongosh "mongodb://localhost:27017/bigdata_phones" --eval "db.smartphones.countDocuments({})"

# Kiểm tra HDFS
hdfs dfs -ls /phone-input/
hdfs dfs -ls /phone-kmeans/
```
