# Brief — <ws-name> (<task-id>)

Loại: `investigation`. Nguồn yêu cầu: <ticket gốc / note-NN / yêu cầu của người dùng, ngày>.

**Trạng thái (cập nhật YYYY-MM-DD):** <trạng thái workstream>. <1 câu tóm tắt>.

**Lượt:** <n> (<ngày>): <tiêu chí / ref / build của lượt này>. Lượt cũ: `log.md`.

Copy file này vào `ws/<ws-name>/brief.md`. Mã, giá trị kết quả, nhãn xác minh: `AGENTS.md` §2. File chủ và cách trỏ: §1a. Lượt và đóng brief: §6, §8. Mỗi mục là một khối trường có nhãn, không dùng bảng rộng.

## 1. Câu hỏi

<Nguyên văn yêu cầu, hoặc trích ngắn kèm link tới references/>

- Q1. <câu hỏi kiểm chứng được>
- Q2. <...>

## 2. Phạm vi

- **Repository, môi trường, module:** <...>
- **Ngoài phạm vi:** <...>

## 3. Kết luận

**Tóm tắt:** Q1 <1 dòng>; Q2 <1 dòng>.

### Q1 — <câu hỏi>

- **Nguồn:** <ws-name>/C… (khi là bước 1b sau `verify`; bỏ trường nếu câu hỏi từ người dùng)
- **Trả lời:** <câu đầu là kết luận trực tiếp> [nhãn]
- **Luồng / căn cứ:** <chuỗi hop hoặc cây truy vết, file:line; chi tiết dài để ở docs/ và link tới>
- **Giả thuyết đã loại:** <giả thuyết, vì sao loại; bỏ trường nếu không có>
- **Giới hạn:** <phần chưa kiểm>

## 4. Hệ quả

Ghi việc còn mở. Khi đóng brief, mỗi dòng ghi thêm `→ <nơi nhận>` (`AGENTS.md` §8).

- Workstream đề xuất: <ws-name, loại `delivery`>
- Quyết định cần người dùng chốt: <...>
