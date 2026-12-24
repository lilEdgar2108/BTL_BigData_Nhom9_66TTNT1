# Hướng dẫn Thành viên Nhóm — Cài đặt, Chạy Full & Vibe-Code Giao diện Streamlit

> Dành cho **Đỗ Hải Anh** và **Nguyễn Ngọc Thành** (Nhóm 9 – 66TTNT1).
> Cứ làm lần lượt từ trên xuống là chạy được. Nhóm trưởng (Vũ Đức Hải Nam) đã đẩy sẵn dữ liệu phân cụm (`data/mongo_snapshot/`) và file JAR Hadoop (`mapreduce/kmeans.jar`) lên repo để hai bạn đỡ phải cài lại những thứ nặng nếu chưa cần.

---

## 0. Đọc nhanh: Chọn lộ trình nào?

| Lộ trình | Cần cài gì | Thời gian | Dùng để làm gì |
|---|---|---|---|
| **Lộ trình A (Khuyên làm trước)** | Python 3.12 + MongoDB | ~20–30 phút | Mở web dashboard, xem dữ liệu thật, **tùy chỉnh giao diện Streamlit bằng Claude / Antigravity**. **KHÔNG cần cài Hadoop/Java.** |
| **Lộ trình B (Chạy full)** | Thêm OpenJDK 11 + Hadoop 3.3.0 | ~1–2 giờ | Tự chạy lại toàn bộ pipeline từ CSV → MongoDB → HDFS → MapReduce Java 11 → MongoDB → 5 biểu đồ PNG. |

> **Gợi ý:** Làm **Lộ trình A** cho chạy được web trước rồi sáng tạo UI. Bao giờ rảnh (hoặc muốn hiểu sâu / backup máy demo) thì làm tiếp **Lộ trình B**.

---

## 1. Tải dự án về máy

> **Quan trọng:** Để thư mục ở đường dẫn ngắn, **không dấu tiếng Việt, không khoảng trắng**. Khuyên dùng đúng: `C:\PhanCumDienThoai_BigData_BTLNhom9`.

Chọn **1 trong 2 cách**:

- **Cách 1 (Khuyên dùng – có Git):** Cài Git for Windows (https://git-scm.com/download/win), mở PowerShell rồi chạy:
  ```powershell
  git clone https://github.com/lilEdgar2108/BTL_BigData_Nhom9_66TTNT1.git C:\PhanCumDienThoai_BigData_BTLNhom9
  ```
- **Cách 2 (Không dùng Git):** Mở https://github.com/lilEdgar2108/BTL_BigData_Nhom9_66TTNT1 → bấm nút xanh **Code** → **Download ZIP** → giải nén rồi đổi tên thư mục thành `C:\PhanCumDienThoai_BigData_BTLNhom9` (bên trong phải thấy thẳng `app.py`, `start_web.bat`, `data\`, `BaoCaoBTL\`).

> Trong repo **không có thư mục `.venv`** — đó là bình thường vì `.venv` nặng ~600 MB và gắn cứng đường dẫn máy cũ. Mình sẽ tạo lại ở bước 2.3.

---

## 2. Lộ trình A — Chạy web & dữ liệu thật (KHÔNG cần Hadoop)

### 2.1. Cài Python 3.12
- Tải Python 3.12 (Windows installer 64-bit) tại https://www.python.org/downloads/
- Khi cài, **nhớ tick ô `Add python.exe to PATH`** ở màn hình đầu tiên rồi bấm *Install Now*.
- Mở PowerShell **mới**, kiểm tra:
  ```powershell
  python --version
  ```
  Phải hiện `Python 3.12.x`.

### 2.2. Cài MongoDB Community Server + `mongosh`
- Tải **MongoDB Community Server** (gói `.msi`) tại https://www.mongodb.com/try/download/community
  - Chọn *Complete*, **giữ tick `Install MongoD as a Service`** (chạy nền ở cổng `27017`). Có thể bỏ tick MongoDB Compass nếu muốn cài nhanh hơn (nhưng Compass xem bảng cũng tiện).
- Tải **MongoDB Shell (`mongosh`)** tại https://www.mongodb.com/try/download/shell (gói `.msi` hoặc `.zip`).
- Mở PowerShell **mới**, kiểm tra:
  ```powershell
  mongosh --eval "db.runCommand({ ping: 1 })"
  ```
  Trả về `{ ok: 1 }` là OK.

### 2.3. Tạo môi trường ảo `.venv` và cài thư viện Python
Mở PowerShell ngay trong thư mục dự án `C:\PhanCumDienThoai_BigData_BTLNhom9`:
```powershell
cd C:\PhanCumDienThoai_BigData_BTLNhom9
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
*(Chờ khoảng 2–5 phút cho pip tải xong. Luôn gọi bằng `.\.venv\Scripts\python.exe -m ...` cho chắc chắn.)*

### 2.4. Nạp sẵn dữ liệu phân cụm vào MongoDB (1 cú click)
- Nhấp đúp file **`restore_data.bat`** trong thư mục dự án.
- Kết quả đúng sẽ in ra:
  - `smartphones        : 954 documents`
  - `cluster_metadata   : 1 documents`
  - `Indexes (6)        : _id_, idx_brand, idx_price_vnd, idx_cluster_id, idx_phone_id, idx_segment_name`
  - `Phân bố cụm        : Cụm 0: 318, Cụm 1: 485, Cụm 2: 88, Cụm 3: 63`

### 2.5. Mở Web Dashboard Streamlit
- Nhấp đúp file **`start_web.bat`**.
- Trình duyệt sẽ tự mở **`http://localhost:8501`** (nếu không tự mở thì copy link dán vào trình duyệt).
- Giữ cửa sổ đen đó mở khi đang xem web; muốn tắt thì bấm `Ctrl + C`.

### Checklist Lộ trình A
- [ ] `python --version` ra `3.12.x`
- [ ] `mongosh --eval "db.runCommand({ ping: 1 })"` trả về `{ ok: 1 }`
- [ ] Đã cài xong `.venv` từ `requirements.txt` không báo lỗi
- [ ] Chạy `restore_data.bat` thấy đủ **954 documents** và 4 cụm `318 / 485 / 88 / 63`
- [ ] Mở `http://localhost:8501` thấy đủ **4 tab**: Tổng quan & Biểu đồ, Tra cứu dữ liệu, Dự đoán phân khúc, Kiến trúc & Thông số Hadoop

> Xong Lộ trình A là đã đủ để nhảy thẳng xuống **Mục 4 (Vibe-code giao diện)** rồi!

---

## 3. Lộ trình B — Chạy FULL pipeline Hadoop MapReduce (tuỳ chọn)

> Chỉ làm phần này nếu bạn muốn tự chạy lại từ đầu qua HDFS + Hadoop MapReduce Java 11. Phải xong **Lộ trình A** (bước 2.1–2.3) trước.

### 3.1. Cài OpenJDK 11
- Tải **Eclipse Temurin 11 (Windows x64, `.zip`)** tại https://adoptium.net/temurin/releases/?version=11
- Giải nén và đổi tên sao cho `javac.exe` nằm đúng ở: `C:\Java\jdk-11\bin\javac.exe`.
- Mở *Edit environment variables for your account* (biến môi trường **User**):
  - Thêm biến mới: `JAVA_HOME` = `C:\Java\jdk-11`
  - Mở `Path` (User) → **New** → thêm `C:\Java\jdk-11\bin` → bấm **Move Up** đưa lên đầu danh sách.
- Mở PowerShell **mới**, kiểm tra:
  ```powershell
  java -version
  ```
  Phải thấy **`11.0.x`**. *(Nếu vẫn ra `1.8` thì xem lỗi #1 ở bảng dưới.)*

### 3.2. Cài Hadoop 3.3.0 + file native Windows
- Tải `hadoop-3.3.0.tar.gz` tại: https://archive.apache.org/dist/hadoop/common/hadoop-3.3.0/hadoop-3.3.0.tar.gz
- Giải nén bằng **7-Zip** (nhớ giải nén 2 lớp `.tar.gz` → `.tar` → thư mục) sao cho `hadoop.cmd` nằm đúng ở `C:\hadoop\bin\hadoop.cmd`. *(Nếu 7-Zip báo vài lỗi symlink khi giải nén thì bấm bỏ qua / OK vẫn dùng được.)*
- Tải 2 file nhị phân Windows đúng bản **3.3.0** tại https://github.com/kontext-tech/winutils/tree/master/hadoop-3.3.0/bin :
  - `winutils.exe`
  - `hadoop.dll`
- Chép **cả 2 file** vào `C:\hadoop\bin\`.
- Chép thêm 1 bản `hadoop.dll` vào `C:\Windows\System32\` *(riêng thao tác copy này cần quyền Administrator)*.

### 3.3. Khai báo biến môi trường Hadoop (User)
Vào *Edit environment variables for your account*:
- Thêm biến `HADOOP_HOME` = `C:\hadoop`
- Thêm biến `HADOOP_MAPRED_HOME` = `C:\hadoop`
- Mở `Path` (User) → thêm 2 dòng: `C:\hadoop\bin` và `C:\hadoop\sbin`
- Mở PowerShell **mới**, kiểm tra:
  ```powershell
  hadoop version
  ```
  Phải thấy **`Hadoop 3.3.0`**.

### 3.4. Sửa 5 file cấu hình trong `C:\hadoop\etc\hadoop\`

1. **`core-site.xml`**:
   ```xml
   <configuration>
       <property>
           <name>fs.defaultFS</name>
           <value>hdfs://localhost:9000</value>
       </property>
   </configuration>
   ```

2. **`hdfs-site.xml`**:
   ```xml
   <configuration>
       <property>
           <name>dfs.replication</name>
           <value>1</value>
       </property>
       <property>
           <name>dfs.namenode.name.dir</name>
           <value>file:///C:/hadoop/data/namenode</value>
       </property>
       <property>
           <name>dfs.datanode.data.dir</name>
           <value>file:///C:/hadoop/data/datanode</value>
       </property>
   </configuration>
   ```

3. **`yarn-site.xml`**:
   ```xml
   <configuration>
       <property>
           <name>yarn.nodemanager.aux-services</name>
           <value>mapreduce_shuffle</value>
       </property>
       <property>
           <name>yarn.nodemanager.aux-services.mapreduce.shuffle.class</name>
           <value>org.apache.hadoop.mapred.ShuffleHandler</value>
       </property>
   </configuration>
   ```

4. **`mapred-site.xml`**:
   ```xml
   <configuration>
       <property>
           <name>mapreduce.framework.name</name>
           <value>yarn</value>
       </property>
       <property>
           <name>yarn.app.mapreduce.am.env</name>
           <value>HADOOP_MAPRED_HOME=C:\hadoop</value>
       </property>
       <property>
           <name>mapreduce.map.env</name>
           <value>HADOOP_MAPRED_HOME=C:\hadoop</value>
       </property>
       <property>
           <name>mapreduce.reduce.env</name>
           <value>HADOOP_MAPRED_HOME=C:\hadoop</value>
       </property>
   </configuration>
   ```

5. **`hadoop-env.cmd`**: tìm dòng `set JAVA_HOME=...` và sửa thành:
   ```bat
   set JAVA_HOME=C:\Java\jdk-11
   ```

### 3.5. Format NameNode (CHỈ 1 LẦN) và khởi động HDFS

> **RẤT QUAN TRỌNG:** Từ bước này trở đi, mở CMD/PowerShell **BÌNH THƯỜNG (KHÔNG "Run as administrator")**. Nếu lúc format dùng Admin mà lúc chạy dùng terminal thường sẽ bị lỗi `Access is denied` rất phiền!

1. Format NameNode (**chỉ chạy đúng 1 lần duy nhất** khi cài mới, chạy lại sẽ xoá sạch dữ liệu trên HDFS):
   ```cmd
   hdfs namenode -format
   ```
2. Khởi động HDFS:
   ```cmd
   start-dfs.cmd
   ```
   Sẽ bật lên 2 cửa sổ đen (**NameNode** và **DataNode**) — **để nguyên, đừng tắt**.
   *(Không cần chạy `start-yarn.cmd`, vì `run_all.bat` chạy MapReduce ở chế độ `-D mapreduce.framework.name=local` nhưng vẫn đọc/ghi trực tiếp trên HDFS thật `hdfs://localhost:9000`.)*
3. Kiểm tra HDFS đã sẵn sàng:
   ```powershell
   C:\Java\jdk-11\bin\jps.exe
   hdfs dfsadmin -safemode wait
   ```
   Phải thấy `NameNode` + `DataNode` và dòng **`Safe mode is OFF`**.

### 3.6. Chạy FULL pipeline bằng 1 cú click
- Nhấp đúp **`run_all.bat`** trong `C:\PhanCumDienThoai_BigData_BTLNhom9`.
- Script sẽ chạy lần lượt 5 bước:
  1. `scripts\1_import_to_mongo.py` — làm sạch 980 → 954 máy, nạp MongoDB
  2. `scripts\2_mongo_to_hdfs.py` — chuẩn hóa Min-Max `[0, 1]`, đẩy lên HDFS `/phone-input/`
  3. `hadoop jar mapreduce\kmeans.jar ...` — chạy K-Means Java 11 (`K = 4`, tối đa 20 vòng, `ε = 0.0001`)
  4. `scripts\3_hdfs_to_mongo.py` — đọc kết quả HDFS `/phone-kmeans/` cập nhật ngược MongoDB
  5. `scripts\4_export_charts.py` — xuất lại 5 biểu đồ PNG 300 DPI vào `charts\`
- **Kết quả đúng phải khớp:** hội tụ sau **20 vòng lặp**, `Final SSE ≈ 47.059459`, `Silhouette ≈ 0.3391`, 4 cụm **`318 / 485 / 88 / 63`**.
- Cuối cùng nhấp đúp `start_web.bat` để mở web.

### 3.7. Bảng lỗi hay gặp & cách sửa

| # | Triệu chứng / Lỗi | Nguyên nhân | Cách sửa |
|---|---|---|---|
| 1 | `java -version` vẫn ra `1.8.0_xxx` | Máy có sẵn Oracle Java 8 đứng trước trong System PATH | Không sao cho Hadoop vì `hadoop-env.cmd` đã trỏ `JAVA_HOME=C:\Java\jdk-11`. Khi biên dịch lại Java nhớ gọi thẳng `C:\Java\jdk-11\bin\javac.exe` (hoặc chạy `.\mapreduce\build_and_run.ps1`). |
| 2 | `ExitCodeException` / `UnsatisfiedLinkError` / thiếu `winutils` | Thiếu hoặc sai bản `winutils.exe` / `hadoop.dll` | Tải lại đúng nhánh `hadoop-3.3.0`, chép vào `C:\hadoop\bin\` và chép `hadoop.dll` vào `C:\Windows\System32\`. |
| 3 | `Access is denied` ở `C:\hadoop\data` hoặc `C:\tmp` | Đã lỡ chạy `hdfs namenode -format` bằng quyền Admin rồi sau đó chạy thường | Mở PowerShell **Admin** chạy: `takeown /f "C:\hadoop\data" /r /d y` và `icacls "C:\hadoop\data" /grant "%USERNAME%:(OI)(CI)F" /t` (làm tương tự với `C:\tmp` nếu có). Từ sau chỉ dùng terminal thường. |
| 4 | `Connection refused: localhost:9000` | Chưa bật HDFS hoặc NameNode bị tắt | Chạy `start-dfs.cmd`, đợi vài giây rồi kiểm tra `hdfs dfsadmin -safemode wait`. |
| 5 | Web/script báo không kết nối được MongoDB | Dịch vụ MongoDB đang dừng | Nhấn `Win + R` → gõ `services.msc` → tìm **MongoDB Server** → chuột phải chọn **Start**. |
| 6 | Cổng `8501` đang bị dùng | Đã có 1 cửa sổ Streamlit khác mở sẵn | Đóng cửa sổ cũ, hoặc chạy `.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502`. |
| 7 | Chạy file `.ps1` bị chặn (`running scripts is disabled`) | PowerShell mặc định chặn script | Chạy 1 lần: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| 8 | `NodeManager` báo `Permissions incorrectly set ... rwxrwxr-x` | Lỗi cố hữu Hadoop 3.3.0 trên Windows local account | **Bỏ qua** — `run_all.bat` không cần `NodeManager`/YARN. |

---

## 4. Vibe-code giao diện Streamlit (Thoả sức sáng tạo!)

> Hai bạn được **toàn quyền sáng tạo** giao diện cho `app.py` (màu sắc, bố cục, hiệu ứng, biểu đồ, thêm trang so sánh máy, dark mode, v.v.). Sau đó gửi bản của mỗi người lại cho Nam để cả nhóm cùng xem, chọn lọc những phần đẹp nhất rồi thống nhất chốt bản cuối!

### 4.1. "Luật chơi" nhỏ để lúc gộp code không bị xung đột
- **ĐƯỢC sửa / thêm thoải mái:**
  - `app.py`
  - `.streamlit/config.toml` (cấu hình theme/màu/font của Streamlit)
  - Thư mục `assets/` (ảnh minh hoạ, icon, file CSS riêng nếu muốn)
  - `requirements.txt` *(chỉ thêm dòng mới nếu cài thêm thư viện UI như `plotly`, `streamlit-option-menu`, `streamlit-extras`... và nhớ ghi chú lại khi nộp!)*
- **KHÔNG sửa:**
  - `scripts/`, `mapreduce/`, `data/`
  - Tên database (`bigdata_phones`), collection (`smartphones`, `cluster_metadata`) và tên các field trong MongoDB
- **Phải giữ đủ 4 chức năng cốt lõi** (được đổi tên tab, tách thành trang ở sidebar, thay loại biểu đồ, thêm tab/tính năng mới thoải mái):
  1. Tổng quan & biểu đồ 4 phân khúc
  2. Tra cứu & lọc trực tiếp MongoDB (+ nút tải CSV)
  3. Dự đoán phân khúc cho 1 chiếc điện thoại mới (+ Top 5 máy tương tự)
  4. Kiến trúc pipeline & thông số phiên chạy Hadoop
- **Luôn dùng đường dẫn tương đối** (`Path(__file__).resolve().parent`), không ghi cứng `C:\Users\TenBan\...`.
- **Luôn chạy thử bằng `start_web.bat`** trước khi nộp để chắc chắn không lỗi.

### 4.2. Prompt ngữ cảnh — copy dán cho Claude hoặc Antigravity

Dán nguyên khối dưới đây ở đầu cuộc trò chuyện (rồi viết tiếp yêu cầu sáng tạo của bạn ngay bên dưới):

````text
Tôi đang làm bài tập lớn Big Data "Phân cụm điện thoại di động" và muốn nâng cấp giao diện Web Streamlit (file app.py).

BỐI CẢNH DỰ ÁN:
- Chạy trên Windows bằng Streamlit + MongoDB local (mongodb://localhost:27017/, database "bigdata_phones").
- Collection "smartphones" (954 documents), mỗi document có cấu trúc:
  {
    "phone_id": "SP0001", "brand": "OnePlus", "model": "OnePlus 11 5G",
    "price_vnd": 16499700,
    "specs": { "ram_gb": 12, "storage_gb": 256, "battery_mah": 5000, "camera_mp": 50, "screen_inch": 6.7 },
    "features": ["5G", "NFC", "Fast Charging"],
    "os": "Android",
    "cluster_id": 2,
    "segment_name": "Cận cao cấp - Hiệu năng cao",
    "dist_to_centroid": 0.12922
  }
- Collection "cluster_metadata", 1 document _id = "latest_kmeans_run" gồm:
  k (4), num_records (954), iterations_run (20), final_sse (47.059459), silhouette_score (0.3391),
  algorithm, updated_at, features (["price_vnd","ram_gb","storage_gb","battery_mah","camera_mp"]),
  hdfs_sources ({centroids, history, assignments}),
  history ([{iteration, sse, max_shift}, ...]),
  clusters ([{cluster_id, segment_name, count, share_pct, centroid_norm, centroid_original, stats_mongo, top_brands, representative_phone}, ...]).
- File chuẩn hóa: data/scaler_params.json (features, min, max, num_records).
- Thư mục ảnh báo cáo 300 DPI: charts/ (1_elbow_method.png, 2_sse_convergence.png, 3_scatter_price_ram.png, 4_scatter_price_camera.png, 5_brand_distribution.png).

RÀNG BUỘC BẮT BUỘC:
1. Chỉ sửa app.py (có thể thêm .streamlit/config.toml và assets/). Không sửa scripts/, mapreduce/, data/, hay schema MongoDB.
2. Mọi đường dẫn phải tương đối (Path(__file__).resolve().parent).
3. Giữ đủ 4 chức năng cốt lõi: (1) Tổng quan KPI + biểu đồ 4 phân khúc từ MongoDB Aggregation, (2) Tra cứu/lọc trực tiếp MongoDB + tải CSV utf-8-sig, (3) Dự đoán phân khúc máy mới bằng Min-Max + khoảng cách Euclid tới 4 tâm cụm + Top 5 máy tương tự, (4) Kiến trúc pipeline & thông số chạy Hadoop.
4. Giữ tiếng Việt chuẩn, rõ ràng, không bị lỗi font, xử lý lỗi kết nối MongoDB thân thiện.
5. Nếu dùng thêm thư viện Python ngoài requirements.txt hiện tại (pymongo, pandas, numpy, scikit-learn, matplotlib, seaborn, streamlit), hãy liệt kê rõ để tôi thêm vào requirements.txt và cài vào .venv.
6. Nếu sửa bằng web chat, hãy trả về TOÀN BỘ file app.py hoàn chỉnh, chạy được ngay, không cắt gọn "...".

YÊU CẦU GIAO DIỆN CỦA TÔI:
[Viết ý tưởng của bạn vào đây — ví dụ: Làm giao diện tối hiện đại kiểu dashboard công nghệ, có sidebar chuyển trang, dùng plotly cho biểu đồ tương tác đẹp hơn, thêm trang "So sánh 2 điện thoại"...]
````

### 4.3. Cách làm với **Antigravity**
1. Mở **Antigravity** → **Open Folder** → chọn đúng thư mục `C:\PhanCumDienThoai_BigData_BTLNhom9`.
2. Dán **Prompt ngữ cảnh** ở trên + mô tả ý tưởng giao diện bạn muốn. *(Muốn agent lên kế hoạch trước khi sửa thì gõ `/plan`.)*
3. Antigravity sẽ tự đọc `app.py`, tự sửa code và có thể tự chạy thử streamlit để bạn mở `http://localhost:8501` xem ngay (hoặc bạn tự nhấp đúp `start_web.bat`).
4. Nếu AI có cài thêm thư viện, nhắc nó **cài vào `.venv`** (`.\.venv\Scripts\python.exe -m pip install ...`) và cập nhật `requirements.txt`.
5. Không ưng lần sửa vừa rồi? Bảo agent hoàn tác, hoặc chạy trong PowerShell: `git checkout -- app.py`.

### 4.4. Cách làm với **Claude**
- **Dùng trên web (https://claude.ai):**
  1. Bấm dấu `+` / kẹp giấy để **đính kèm file `app.py` hiện tại**.
  2. Dán **Prompt ngữ cảnh** + yêu cầu giao diện của bạn.
  3. Copy **toàn bộ code** Claude trả về, dán đè vào `app.py` (dùng VS Code hoặc Notepad++, nhớ lưu UTF-8) rồi chạy `start_web.bat` để xem.
  4. Có lỗi đỏ trên web? Copy nguyên dòng lỗi (traceback) dán lại cho Claude bảo *"Sửa lỗi này và trả về toàn bộ app.py"*.
  5. Nếu Claude dùng thư viện mới (vd. `plotly`), chạy:
     ```powershell
     .\.venv\Scripts\python.exe -m pip install plotly
     ```
     và ghi thêm tên thư viện vào `requirements.txt`.
- **Dùng Claude Code (nếu có):** Mở PowerShell tại thư mục dự án, gõ `claude`, dán Prompt ngữ cảnh — làm giống hệt như Antigravity.

### 4.5. Ví dụ file `.streamlit/config.toml` (tuỳ chỉnh theme nhanh không cần code)
Tạo thư mục `.streamlit` trong dự án rồi tạo file `config.toml`:
```toml
[theme]
primaryColor = "#2A9D8F"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#F1F5F9"
textColor = "#1E293B"
font = "sans serif"
```
*(Gợi ý bảng màu tối: `backgroundColor = "#0F172A"`, `secondaryBackgroundColor = "#1E293B"`, `textColor = "#F1F5F9"`, `primaryColor = "#38BDF8"`.)*

### 4.6. 9 ý tưởng prompt mẫu để tha hồ sáng tạo
1. *"Thiết kế lại theo phong cách dashboard công nghệ nền tối (dark mode), điểm nhấn xanh dương–ngọc kiểu TLU, thẻ KPI có viền gradient và icon đẹp mắt."*
2. *"Chuyển 4 tab thành thanh điều hướng Sidebar bên trái có icon, kèm ô thông tin nhóm 9 – 66TTNT1 và trạng thái kết nối MongoDB (xanh/đỏ)."*
3. *"Thay biểu đồ Altair bằng Plotly: thêm biểu đồ 3D (Giá × RAM × Camera), radar chart so sánh thông số trung bình 4 phân khúc và treemap phân bố hãng."*
4. *"Thêm trang 'So sánh 2 điện thoại' cho phép chọn 2 máy bất kỳ từ MongoDB, đặt cạnh nhau từng thông số + biểu đồ radar và chỉ rõ máy nào hơn."*
5. *"Ở trang Dự đoán máy mới, thêm vài nút chọn nhanh cấu hình mẫu (vd. 'Máy học sinh ~4tr', 'Gaming ~18tr', 'Flagship ~35tr') để demo thuyết trình chỉ 1 cú click."*
6. *"Tối ưu giao diện để chiếu máy chiếu trên lớp: chữ to rõ hơn, tăng tương phản màu, giảm chữ dài, làm nổi bật các con số KPI và biểu đồ."*
7. *"Thêm bản đồ nhiệt (heatmap) ma trận tương quan giữa 5 đặc trưng số và biểu đồ hộp (boxplot) phân phối giá của từng phân khúc."*
8. *"Làm phần lịch sử hội tụ SSE có thanh trượt (slider) từng vòng lặp từ 1 đến 20 để người xem thấy SSE giảm dần và tâm cụm ổn định lại."*
9. *"Thêm bộ lọc nâng cao ở trang Tra cứu (lọc theo hệ điều hành Android/iOS, tính năng 5G/NFC/Fast Charging, sắp xếp tăng/giảm) và hiển thị dạng thẻ sản phẩm đẹp mắt."*

### 4.7. Mẹo để vibe-code mượt, không bị vỡ code
- **Sao lưu trước khi sửa lớn:** copy `app.py` thành `app_backup.py` (hoặc dùng `git commit` nếu quen Git).
- **Mỗi lần chỉ yêu cầu 1–2 thay đổi**, xem kết quả ưng rồi mới làm tiếp — đừng nhồi 10 yêu cầu trong 1 prompt.
- **Thấy lỗi cứ copy nguyên văn thông báo lỗi** dán lại cho AI, đừng diễn giải lại bằng lời.
- **Chụp ảnh các màn hình mình thấy đẹp nhất** để lúc họp nhóm chọn cho nhanh.

---

## 5. Nộp bản giao diện cho nhóm trưởng (Vũ Đức Hải Nam)

### Cách 1 — Dùng Git nhánh riêng (Khuyên dùng)
> Nhóm trưởng sẽ thêm 2 bạn vào **Collaborators** trên GitHub (*Settings → Collaborators*). Không push thẳng lên `main` nhé!

```powershell
# Đỗ Hải Anh:
git checkout -b ui-haianh
# (hoặc Nguyễn Ngọc Thành: git checkout -b ui-ngocthanh)

git status
git add app.py .streamlit assets requirements.txt
git commit -m "De xuat giao dien Streamlit"
git push -u origin ui-haianh
```
*(Bỏ qua tên file/thư mục không tồn tại trong lệnh `git add` — ví dụ chỉ sửa `app.py` thì chỉ `git add app.py`. Nếu chưa được thêm làm Collaborator thì bấm **Fork** trên GitHub → sửa & push lên fork của mình → tạo **Pull Request**.)*

### Cách 2 — Nén gửi qua Zalo / Google Drive (nếu chưa quen Git)
Tạo thư mục đặt tên kiểu **`UI_HaiAnh_20261225`** (hoặc `UI_NgocThanh_...`) gồm:
- `app.py`
- `.streamlit\config.toml` *(nếu có)*
- `assets\` *(nếu có)*
- `requirements.txt` *(chỉ cần gửi kèm nếu có cài thêm thư viện)*
- Ảnh chụp màn hình đủ 4 tab (hoặc quay clip ngắn)
- File `GHI_CHU.txt`: ghi ngắn gọn bạn đã đổi gì và có thêm thư viện nào không

Nén `.zip` gửi cho Nam.

### Checklist trước khi nộp
- [ ] Nhấp đúp `start_web.bat` chạy mượt, không hiện hộp lỗi đỏ trên web
- [ ] Vẫn đủ 4 chức năng (Tổng quan, Tra cứu + tải CSV, Dự đoán + Top 5, Kiến trúc/Hadoop)
- [ ] Thử nhập 1 máy ở tab Dự đoán (vd. Giá 9.500.000, RAM 8, ROM 256, Pin 5000, Cam 50) ra **Cụm 1: Tầm trung - Đa năng**
- [ ] Không sửa `scripts/`, `mapreduce/`, `data/`
- [ ] Đã ghi rõ thư viện cài thêm (nếu có) và kèm ảnh chụp giao diện

---

## 6. Hỏi đáp nhanh

- **Chỉ sửa giao diện có phải chạy lại Hadoop không?** → **Không.** Dữ liệu phân cụm đã nằm sẵn trong MongoDB sau khi chạy `restore_data.bat`.
- **Chạy `restore_data.bat` có làm mất dữ liệu cũ không?** → Script sẽ `drop()` và nạp lại đúng 2 collection `smartphones` + `cluster_metadata` trong database `bigdata_phones` (không đụng tới database khác trên máy bạn).
- **Lấy code/báo cáo mới nhất từ GitHub thế nào?** → Nếu dùng Git: `git pull origin main` (trên nhánh `main`). Nếu dùng ZIP: tải lại file ZIP mới.
- **File nào dùng để làm Slide / Báo cáo Word?** → 5 ảnh 300 DPI trong `charts\`, số liệu chuẩn trong `data\cluster_summary.json` và báo cáo Word mẫu trong `BaoCaoBTL\BaoCao_BTL_Nhom09_MongoDB_KMeans.docx`.
- **Gặp lỗi không tự sửa được?** → Chụp toàn màn hình cửa sổ lỗi gửi vào nhóm Zalo để cùng xem!
