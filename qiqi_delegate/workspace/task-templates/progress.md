# Progress — <ws-name> (<task-id>)

**Trạng thái tổng (cập nhật YYYY-MM-DD):** <trạng thái workstream>. <1–2 câu tóm tắt>. Còn thiếu: <kết quả còn thiếu để hoàn thành goal>.

Liên quan: [goal.md](goal.md), <brief nguồn>, <docs/>.

File chủ của trạng thái R (`AGENTS.md` §1a). Quy tắc ghi: §6. Giá trị trạng thái: §2.

Mọi mục mô tả **trạng thái hiện tại** của thay đổi so với nhánh gốc. Khi Peer sửa lại, hoàn tác hoặc đổi cách làm, viết lại mục tại chỗ. Không ghi "lượt 1 làm X, lượt 2 làm Y". Diễn biến và cách làm cũ để ở `log.md`.

## Tóm tắt thay đổi

Đọc mục này để biết thay đổi hiện có. Mỗi R một dòng.

- **R1** (<ws-nguồn>/C1) — <thay đổi hiện có, 1 câu> — <Khớp đề xuất / Rộng hơn / Hẹp hơn / Khác cách>
- **Ngoài R:** <số mục, hoặc "Không có">
- **Diff:** `<branch>` từ `<ref gốc>`; <commit hoặc "chưa commit">; <N> file, +a/−b

## Các bước giao

Chỉ giữ bước có trong `goal.md` §5.

- **Code review:** <trạng thái> — `<ws review>`
- **Commit / push:** <commit, branch, ai chạy>
- **MR:** <link>
- **Deploy và kiểm môi trường:** <môi trường, ws test>

## Requirement

Loại việc lấy theo brief nguồn. Fix bug, claim: "Đã làm" ghi trước → sau; trường chính là "So với đề xuất". Feature: "Đã làm" ghi điểm vào → hành vi mới → dữ liệu ghi/trả; trường chính là "Không đổi". Refactor: trường chính là "Không đổi".

### R1 — <tên ngắn> — <trạng thái>

- **Đề xuất của nguồn:** <bug, claim: lỗi và cách sửa nguồn đề xuất; feature: hành vi cần có và thiết kế đã chốt>
- **Đã làm:**
  - `<File.java>:<symbol>` — trước: <hành vi cũ> → sau: <hành vi mới>
- **So với đề xuất:** <Khớp / Rộng hơn / Hẹp hơn / Khác cách>. <Lý do> (<ai quyết, ngày>). Bỏ trường lý do khi "Khớp".
- **Không làm:** <phần của đề xuất không làm> — <lý do>. Không có thì bỏ trường.
- **Không đổi:** <contract giữ nguyên: dữ liệu gửi đi, SQL, giá trị trả về, exception>
- **Đã kiểm chứng:** <lệnh/test đã chạy và kết quả; kết quả review/test: <ws>/F…, <ws>/T…> [nhãn]
- **Chưa kiểm chứng:** <phần chưa chạy hoặc chỉ suy luận>
- **Còn thiếu của R này:** <next action cụ thể hoặc blocker; không ghi các bước giao>

## Thay đổi ngoài R

Thay đổi đang có trong diff nhưng không thuộc requirement nào của goal (sửa finding review, nit, sửa lỗi do chính thay đổi gây ra). Không có thì ghi "Không có". Thay đổi đã hoàn tác thì xoá khỏi mục này.

- <thay đổi> — Nguồn: <ws review>/F<n> hoặc người dùng <YYYY-MM-DD> — <commit hoặc "chưa commit">

## Phát hiện ngoài phạm vi

Vấn đề cùng loại đã thấy nhưng không sửa trong workstream này. Chi tiết để ở `docs/` hoặc brief.

- <vấn đề> — <link> — <lý do không sửa, ai quyết>
