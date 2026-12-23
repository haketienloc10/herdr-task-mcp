# Goal — <ws-name> (<task-id>)

Loại: `delivery`. Brief nguồn: [../<ws-nguồn>/brief.md](../<ws-nguồn>/brief.md) (`verify` hoặc `investigation`; thêm brief bước 1b nếu có). Quyết định dùng chung: [../../decisions.md](../../decisions.md) (nếu có, trỏ mã `T-Dn`). Quy tắc: `AGENTS.md` §5.

## 1. Yêu cầu gốc

Ghi nguyên văn. Phần này không sửa.

<Nguồn: ticket / note-NN / người dùng>, <YYYY-MM-DD>:

> <trích nguyên văn yêu cầu>

## 2. Bối cảnh cố định

Dữ kiện đã xác minh làm tiền đề (repo, luồng, ràng buộc kỹ thuật). Chi tiết và evidence để ở brief hoặc `docs/`, chỉ link tới.

- <...>

## 3. Requirements

| ID | Requirement | Nguồn |
|---|---|---|
| R1 | <hành vi cần đạt, phạm vi, contract phải giữ> | <ws-name>/C1 |
| ~~R2~~ | Đã bỏ <YYYY-MM-DD>: <lý do> | |

## 4. Acceptance criteria

Mỗi AC là một điều kiện kiểm chứng được.

- AC1: <...>
- AC2: Test/lint/build đã chạy và chưa chạy được ghi rõ; không suy diễn là pass.

## 5. Definition of Done

Requirement:

- R1–Rn ở trạng thái "Đã đáp ứng" trong `progress.md`, AC đạt.

Các bước giao (chỉ giữ bước người dùng chốt):

- Code review: <ws review>
- Commit, push, MR: <ai chạy>
- Deploy và kiểm môi trường: <môi trường, ws test>

## 6. Ngoài phạm vi

- <...>

## Thay đổi

| Ngày | Thay đổi | Người quyết |
|---|---|---|
| <YYYY-MM-DD> | Tạo goal | người dùng |
