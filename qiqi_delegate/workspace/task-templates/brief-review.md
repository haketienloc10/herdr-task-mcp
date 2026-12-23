# Brief — <ws-name> (<task-id>)

Loại: `review`. Nguồn yêu cầu: <ticket gốc / note-NN / yêu cầu của người dùng, ngày>.

**Trạng thái (cập nhật YYYY-MM-DD):** <trạng thái workstream>. <1 câu tóm tắt>.

**Lượt:** <n> (<ngày>): <tiêu chí / ref / build của lượt này>. Lượt cũ: `log.md`.

Copy file này vào `ws/<ws-name>/brief.md`. Mã, giá trị kết quả, nhãn xác minh: `AGENTS.md` §2. File chủ và cách trỏ: §1a. Lượt và đóng brief: §6, §8. Mỗi mục là một khối trường có nhãn, không dùng bảng rộng.

## 1. Đối tượng review

- **Đối tượng:** repo `<repo>`, branch `<branch>`, diff `<base>..<head>` (hoặc tài liệu: <link>)
- **Yêu cầu đối chiếu:** <<ws delivery>/R1–Rn, AC; <ws verify/investigation>/C…, Q…; <ws review trước>/F… cần xác nhận đã sửa>
- **Tiêu chí khác:** <quy tắc coding, yêu cầu riêng của người dùng>
- **Đã xem:** <file, module đã rà>
- **Chưa xem:** <phần bỏ qua và lý do>

## 2. Đối chiếu yêu cầu

Kết quả tại lượt này. Trạng thái hiện tại của R nằm ở `progress.md` của workstream `delivery`.

**Tóm tắt:** <số yêu cầu theo từng kết quả đối chiếu>

Mỗi yêu cầu trong "Yêu cầu đối chiếu" có một khối, kể cả yêu cầu đáp ứng tốt.

### <ws-name>/R1 — <tên ngắn> — <KẾT QUẢ>

- **Yêu cầu:** <trích ngắn, kèm link>
- **Căn cứ:** <đoạn code đáp ứng, file:line; test đã chạy và kết quả> [nhãn]
- **Thiếu:** <phần chưa đáp ứng; "Không có" nếu đáp ứng>
- **Finding liên quan:** <F… / Không có>

### Thay đổi ngoài yêu cầu

- <file:line hoặc hunk không truy được về yêu cầu nào; chuyển thành finding nếu có rủi ro, hoặc ghi "Không có">

## 3. Finding

Sắp theo mức độ, cao trước. Mức độ viết tự do, có thể kèm điều kiện (ví dụ "Cao nếu API phía sau trả PII trong lỗi"). Mức độ ghi theo lượt mới nhất.

### F1 — <tiêu đề ngắn>

- **Mức độ:** <mức độ, kèm điều kiện nếu có>
- **Yêu cầu liên quan:** <ws-name/R… / Ngoài yêu cầu>
- **File:** `<A.java:55>`, `<B.java:12>`
- **Vấn đề:** <1 câu>
- **Căn cứ:** <code làm gì, dẫn dòng> [nhãn]
- **Ảnh hưởng:** <hậu quả; phần chưa xác minh> [nhãn]
- **Cách sửa:** <hướng sửa và test cần thêm>
- **Xử lý:** <giá trị xử lý F>

## 4. Ghi chú ngoài finding

- <quan sát không đủ thành finding, giới hạn của review>

## 5. Hệ quả

Ghi việc còn mở. Khi đóng brief, mỗi dòng ghi thêm `→ <nơi nhận>` (`AGENTS.md` §8).

- Kết quả đối chiếu cần cập nhật: <R…> → `<ws delivery>/progress.md`
- Workstream sửa đề xuất: <ws-name, loại `delivery`>
- Quyết định cần người dùng chốt: <...>
