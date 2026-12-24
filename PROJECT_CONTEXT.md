# PROJECT_CONTEXT — Phân cụm điện thoại di động (BTL Nhóm 9)

Tài liệu tóm tắt toàn bộ tiến độ, cấu hình môi trường và trạng thái hiện tại để tiếp tục làm việc trong phiên chat mới mở trực tiếp tại workspace `C:\PhanCumDienThoai_BigData_BTLNhom9`.

---

## 1. Thông tin chung & ràng buộc bắt buộc
- **Đề tài:** Bài tập lớn môn Quản lý Dữ liệu Lớn — Phân cụm điện thoại di động bằng **MongoDB + Hadoop MapReduce (Java 11) + Python + Streamlit**.
- **Môi trường:** **100% thuần Windows** (KHÔNG dùng WSL2, KHÔNG dùng Docker) để dễ chép dự án sang laptop Windows của bạn cùng nhóm.
- **Thư mục dự án chính thức:** `C:\PhanCumDienThoai_BigData_BTLNhom9`
  *(Lịch sử: ban đầu chat mở ở `C:\BTl_BigData` (đã xóa), tạo dự án ở `C:\PhoneClustering_BigData` rồi đổi tên thành `C:\PhanCumDienThoai_BigData_BTLNhom9`).*
- **Hệ điều hành:** Windows 11 Pro (Build `22631`, 64-bit), CPU AMD Ryzen 7 7800X3D (16 luồng), 32 GB RAM.
- **Nguyên tắc viết code:** Mọi script Python phải dùng đường dẫn tương đối (`Path(__file__).resolve().parent.parent`) để chạy được khi chép sang máy khác.

---

## 2. Bước 1 — Môi trường Windows (ĐÃ HOÀN THÀNH)

### a) OpenJDK 11
- **Phiên bản:** Eclipse Temurin `11.0.33.1+1` (64-bit)
- **Đường dẫn:** `C:\Java\jdk-11` (không có dấu cách)
- **Biến môi trường User:** `JAVA_HOME = C:\Java\jdk-11`, `C:\Java\jdk-11\bin` ở đầu User `Path`.
- **Lưu ý quan trọng về Java 8/11:** Trên máy vẫn còn Oracle JDK/JRE 8 tại `C:\Program Files\Java\jdk1.8.0_202`, và đường dẫn `C:\Program Files (x86)\Common Files\Oracle\Java\javapath` vẫn đứng đầu **System (Machine) `PATH`** (vì terminal trước đó không có quyền Admin để sửa Machine `PATH`).
  - Hadoop **đã luôn dùng Java 11** nhờ `set JAVA_HOME=C:\Java\jdk-11` trong `hadoop-env.cmd`.
  - Khi biên dịch Java ở Bước 4, **phải gọi thẳng `C:\Java\jdk-11\bin\javac.exe`** (hoặc prepend `C:\Java\jdk-11\bin` vào `$env:Path`) để chắc chắn dùng Java 11.

### b) Hadoop 3.3.0
- **Đường dẫn:** `C:\hadoop`
- **Biến môi trường User:**
  - `HADOOP_HOME = C:\hadoop`
  - `HADOOP_MAPRED_HOME = C:\hadoop`
  - Đã thêm `C:\hadoop\bin` và `C:\hadoop\sbin` vào User `Path`.
- **Native Windows binaries (từ `kontext-tech/winutils` nhánh `hadoop-3.3.0`):**
  - `C:\hadoop\bin\winutils.exe` (`112,640 bytes`)
  - `C:\hadoop\bin\hadoop.dll` (`87,040 bytes`)
  - Đã copy `hadoop.dll` sang `C:\Windows\System32\hadoop.dll`.
- **5 file cấu hình đã hoàn tất trong `C:\hadoop\etc\hadoop\`:**
  - `core-site.xml`: `fs.defaultFS = hdfs://localhost:9000`
  - `hdfs-site.xml`: `dfs.replication = 1`, `dfs.namenode.name.dir = file:///C:/hadoop/data/namenode`, `dfs.datanode.data.dir = file:///C:/hadoop/data/datanode`
  - `yarn-site.xml`: `yarn.nodemanager.aux-services = mapreduce_shuffle`, `yarn.nodemanager.aux-services.mapreduce.shuffle.class = org.apache.hadoop.mapred.ShuffleHandler`
  - `mapred-site.xml`: `mapreduce.framework.name = yarn`, đặt `HADOOP_MAPRED_HOME=C:\hadoop` cho cả `yarn.app.mapreduce.am.env`, `mapreduce.map.env`, `mapreduce.reduce.env`
  - `hadoop-env.cmd`: `set JAVA_HOME=C:\Java\jdk-11`
- **NameNode:** Đã format lần đầu thành công (`C:\hadoop\data\namenode\current\VERSION` đã tồn tại). **KHÔNG chạy lại `hdfs namenode -format`** để tránh mất dữ liệu.
- **Trạng thái kiểm tra:** Đã khởi động `start-dfs.cmd` & `start-yarn.cmd`, lệnh `jps` thấy đủ 4 daemon (`NameNode`, `DataNode`, `ResourceManager`, `NodeManager`). *(Trước khi chạy lệnh `hdfs dfs` ở phiên mới, kiểm tra nhanh lại `jps`; nếu thiếu thì chạy lại `start-dfs.cmd` và `start-yarn.cmd`).*

### c) MongoDB & `mongosh`
- **Server:** MongoDB Server **9.0** có sẵn tại `C:\Program Files\MongoDB\Server\9.0`, Windows Service `MongoDB` (`Running`, `Automatic`), cổng `127.0.0.1:27017`.
- **Shell:** `mongosh` **2.14.4** (`C:\Users\vuhai\AppData\Local\Programs\mongosh\mongosh.exe`).
- **Kiểm tra:** `mongosh --eval "db.runCommand({ ping: 1 })"` trả về `{ ok: 1 }`.

### d) Python 3 & `.venv`
- **Phiên bản:** Python `3.12.10` (Windows).
- **Môi trường ảo:** `C:\PhanCumDienThoai_BigData_BTLNhom9\.venv`
- **Đường dẫn Python:** `C:\PhanCumDienThoai_BigData_BTLNhom9\.venv\Scripts\python.exe`
- **Thư viện đã cài đủ:** `pymongo` (4.20.3), `pandas` (3.1.2), `numpy` (2.5.5), `scikit-learn` (1.10.0), `matplotlib` (3.11.2), `seaborn` (0.13.2), `streamlit` (1.69.0).
- **Lưu ý sau khi đổi tên thư mục:** Vì `.venv` ban đầu tạo ở `C:\PhoneClustering_BigData\.venv`, khi gọi các tool trong `.venv` hãy gọi qua `python.exe -m ...` (ví dụ `python.exe -m pip`, `python.exe -m streamlit`) để tránh wrapper `.exe` trỏ về đường dẫn cũ.

### e) Kết quả 5 lệnh kiểm tra Bước 1 (đều PASS)
1. `java -version` → `openjdk version "11.0.33.1" 2026-11-17` (Temurin-11.0.33.1+1)
2. `hadoop version` → `Hadoop 3.3.0`
3. `jps` → `NameNode`, `DataNode`, `ResourceManager`, `NodeManager`, `Jps`
4. `mongosh --eval "db.runCommand({ ping: 1 })"` → `{ ok: 1 }`
5. `python.exe -c "import pymongo, pandas, numpy, sklearn, matplotlib, seaborn, streamlit; print('PYTHON OK')"` → `PYTHON OK`

---

## 3. Bước 2 — Dataset điện thoại & Import MongoDB (ĐÃ HOÀN THÀNH)

### File đã tạo
- `data\smartphones_raw.csv` (`140,527 bytes`, 980 dòng dữ liệu thực tế + 1 dòng header = 981 dòng)
- `scripts\1_import_to_mongo.py` *(đã kiểm tra: KHÔNG bị cứng đường dẫn cũ, đang dùng sẵn `BASE_DIR = Path(__file__).resolve().parent.parent`)*

### Nguồn dữ liệu & Quy tắc làm sạch
- **Nguồn:** `https://raw.githubusercontent.com/adas754/sql_notes_1/main/smartphones_cleaned_v6.csv`
- **Quy đổi giá:** INR → VNĐ (`1 INR = 300 VNĐ`, lưu số nguyên `price_vnd`).
- **Lọc dữ liệu:** Loại dòng thiếu/giá trị `<= 0` ở các cột cốt lõi (`price`, `ram_capacity`, `internal_memory`, `battery_capacity`, `primary_camera_rear`, `screen_size`), lọc giá `[1.000.000, 60.000.000]` VNĐ, RAM `[2, 24]` GB, pin `[1.500, 7.000]` mAh.
- **Kết quả:** `980` dòng gốc → loại `26` dòng (11 Apple thiếu `battery_capacity`, 4 máy siêu sang giá > 60 triệu, 7 máy RAM 1 GB, 4 máy pin 8.000–22.000 mAh) → **`954` document sạch** trong MongoDB.

### MongoDB
- **URI:** `mongodb://localhost:27017/`
- **Database / Collection:** `bigdata_phones.smartphones`
- **Indexes đã tạo:** `_id_`, `idx_brand`, `idx_price_vnd`, `idx_cluster_id`, `idx_phone_id` (unique).
- **Cấu trúc document:**
  ```json
  {
    "phone_id": "SP0001",
    "brand": "OnePlus",
    "model": "OnePlus 11 5G",
    "price_vnd": 16499700,
    "specs": {
      "ram_gb": 12,
      "storage_gb": 256,
      "battery_mah": 5000,
      "camera_mp": 50,
      "screen_inch": 6.7
    },
    "features": ["5G", "NFC", "Fast Charging"],
    "os": "Android",
    "cluster_id": null,
    "segment_name": null
  }
  ```

### Thống kê 5 đặc trưng số (đọc từ MongoDB)
| Đặc trưng | Min | Max | Trung bình |
|---|---:|---:|---:|
| `price_vnd` (VNĐ) | 1,049,700 | 59,997,000 | 9,218,581 |
| `ram_gb` (GB) | 2.0 | 18.0 | 6.60 |
| `storage_gb` (GB) | 16.0 | 1,024.0 | 140.41 |
| `battery_mah` (mAh) | 1,821 | 7,000 | 4,788.07 |
| `camera_mp` (MP) | 2.0 | 200.0 | 51.04 |

### Top 5 hãng nhiều mẫu nhất
1. Xiaomi: 133 mẫu
2. Samsung: 131 mẫu
3. Vivo: 110 mẫu
4. Realme: 97 mẫu
5. Oppo: 88 mẫu

---

## 4. Trạng thái hiện tại & Việc cần làm tiếp (Bước 3)

Bước 3 **chưa chạy** (do phiên chat cũ bị gắn CWD vào `C:\BTl_BigData` đã xóa nên lệnh terminal không khởi chạy được). File `scripts\1_import_to_mongo.py` **đã kiểm tra xong**, không cần sửa.

**Nội dung Bước 3 cần thực hiện trong phiên chat mới:**
1. Kiểm tra nhanh Hadoop daemons (`jps`) và đảm bảo `.venv\Scripts\python.exe` hoạt động.
2. Viết và chạy `scripts\2_mongo_to_hdfs.py` (dùng đường dẫn tương đối `Path(__file__).resolve().parent.parent`):
   - Đọc toàn bộ 954 document từ `mongodb://localhost:27017/`, database `bigdata_phones`, collection `smartphones`, sắp xếp theo `phone_id` tăng dần.
   - Trích xuất 5 đặc trưng số theo đúng thứ tự cố định:
     1. `price_vnd`
     2. `specs.ram_gb`
     3. `specs.storage_gb`
     4. `specs.battery_mah`
     5. `specs.camera_mp`
   - Chuẩn hóa cả 5 đặc trưng về `[0, 1]` bằng Min-Max Scaling: `(x - min) / (max - min)`.
   - Lưu thông số chuẩn hóa vào `data\scaler_params.json` gồm: `features` (thứ tự 5 cột), `min` & `max` từng cột, và `num_records` (`954`).
   - Xuất dữ liệu chuẩn hóa ra `data\phones_normalized.txt`:
     - Không có header, không có BOM.
     - Xuống dòng kiểu Unix (`newline="\n"`), không có dấu cách quanh dấu phẩy.
     - Mỗi dòng gồm 5 số thực làm tròn 6 chữ số thập phân cách nhau bởi dấu phẩy (ví dụ `0.262080,0.625000,0.238095,0.613825,0.242424`).
   - Tự động đẩy lên HDFS tại `/phone-input/phones_normalized.txt` (`hdfs dfs -mkdir -p /phone-input` và `hdfs dfs -put -f`).
3. In kết quả kiểm tra:
   - Nội dung `data\scaler_params.json`.
   - 5 dòng đầu + tổng số dòng của `data\phones_normalized.txt` (xác nhận không NaN, tất cả nằm trong `[0, 1]`).
   - Kết quả `hdfs dfs -ls /phone-input/` và 5 dòng đầu của `hdfs dfs -cat /phone-input/phones_normalized.txt`.

---

## 5. Lộ trình dự kiến sau Bước 3
- **Bước 4:** Viết code Hadoop MapReduce K-Means bằng **Java 11** (`C:\Java\jdk-11\bin\javac.exe`), chạy trên HDFS `/phone-input/phones_normalized.txt`.
- **Bước 5:** Đọc kết quả phân cụm từ HDFS cập nhật lại `cluster_id` & `segment_name` vào MongoDB.
- **Bước 6:** Xây dựng dashboard trực quan hóa bằng **Streamlit** (`python.exe -m streamlit run ...`).
