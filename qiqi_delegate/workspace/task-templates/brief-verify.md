# Brief — <ws-name> (<task-id>)

Loại: `verify`. Nguồn yêu cầu: <ticket gốc / note-NN / yêu cầu của người dùng, ngày>.

**Trạng thái (cập nhật YYYY-MM-DD):** <trạng thái workstream>. <1 câu tóm tắt>.

**Lượt:** <n> (<ngày>): <tiêu chí / ref / build của lượt này>. Lượt cũ: `log.md`.

Copy file này vào `ws/<ws-name>/brief.md`. Mã, giá trị kết quả, nhãn xác minh: `AGENTS.md` §2. File chủ và cách trỏ: §1a. Lượt và đóng brief: §6, §8. Mỗi mục là một khối trường có nhãn, không dùng bảng rộng.

## 1. Claim cần kiểm

- **Nguồn claim:** <sheet / ticket / note-NN / team review; link tới references/>
- **Câu hỏi cho mỗi claim:** <ví dụ: code có ghi dữ liệu đó ra log không, ở ref nào, cách sửa nguồn đề xuất có đúng và đủ không>

## 2. Phạm vi

- **Repository và ref:** <repo, branch/commit; chỉ đọc>
- **Ngoài phạm vi:** <...>

## 3. Phán định

**Tóm tắt:** <số claim theo từng phán định; điểm chính cần lưu ý>

### C1 — <nguồn: sheet dòng NN / note-NN> — <PHÁN ĐỊNH>

- **Claim:** <trích nguyên văn, kèm file:line nguồn ghi>
- **Thực tế:** <code làm gì> [nhãn]
- **Căn cứ:** `<X.java:55-59>`, commit `<sha>`
- **Sai khác:** <phần claim sai hoặc thiếu: số dòng, mốc ngày, phạm vi; "Không có" nếu khớp>
- **Cách sửa của nguồn:** <Đúng và đủ / Đúng hướng, chưa đủ: thiếu gì / Sai: vì sao / Nguồn không đề xuất>
- **Hướng sửa:** <hướng sửa cụ thể, kèm file:line / Không cần sửa / Cần điều tra: câu hỏi còn mở>
- **Còn thiếu:** <ví dụ log thật trên Prd>

## 4. Hệ quả

Ghi việc còn mở. Khi đóng brief, mỗi dòng ghi thêm `→ <nơi nhận>` (`AGENTS.md` §8).

- Workstream `delivery` đề xuất: <ws-name> — khi mọi claim cần sửa đã có hướng sửa
- Câu hỏi chuyển sang `investigation`: <C…: câu hỏi>; bỏ dòng nếu không có claim "Cần điều tra"
- Phản hồi cần gửi lại nguồn claim: <...>
- Quyết định cần người dùng chốt: <...>
