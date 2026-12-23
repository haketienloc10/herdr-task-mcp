# Brief — <ws-name> (<task-id>)

Loại: `test`. Nguồn yêu cầu: <ticket gốc / note-NN / yêu cầu của người dùng, ngày>.

**Trạng thái (cập nhật YYYY-MM-DD):** <trạng thái workstream>. <1 câu tóm tắt>.

**Lượt:** <n> (<ngày>): <tiêu chí / ref / build của lượt này>. Lượt cũ: `log.md`.

Copy file này vào `ws/<ws-name>/brief.md`. Mã, giá trị kết quả, nhãn xác minh: `AGENTS.md` §2. File chủ và cách trỏ: §1a. Lượt và đóng brief: §6, §8. Mỗi mục là một khối trường có nhãn, không dùng bảng rộng.

## 1. Mục tiêu và môi trường

- **Mục tiêu:** <hành vi cần chứng minh; link goal/AC hoặc ws delivery>
- **Môi trường:** <tên môi trường>
- **Dữ liệu test:** <ID dữ liệu, tài khoản test>

Build đã deploy (repo, commit/branch, thời điểm) ghi ở trường `Lượt`. Kết quả trên build khác không dùng lại được.

## 2. Ca test

**Tóm tắt:** <số ca theo từng kết quả>

### T1 — <hành vi cần chứng minh> — <KẾT QUẢ>

- **Nguồn:** <ws-name>/R… hoặc AC…
- **Loại:** <positive / negative (không làm dư)>
- **Điều kiện trước:** <...>
- **Bước:** 1. <...> 2. <...>
- **Kỳ vọng:** <kiểm chứng được>
- **Thực tế:** <quan sát>
- **Evidence:** requestId `<...>`, log `<file>:<dòng>`, ảnh `docs/<...>.png`
- **Issue:** <link finding hoặc ws sửa khi NG; lý do khi N/A hoặc Chưa chạy>

## 3. Hệ quả

Ghi việc còn mở. Khi đóng brief, mỗi dòng ghi thêm `→ <nơi nhận>` (`AGENTS.md` §8).

- Kết quả ca cần cập nhật: <R…> → `<ws delivery>/progress.md`
- Issue cần sửa: <ws-name, loại `delivery`>
- Ca cần chạy lại sau khi sửa (lượt mới): <T…>
