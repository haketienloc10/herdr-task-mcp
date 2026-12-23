## Goal Continuity

### 1. Bố cục thư mục

Mọi task dùng cùng một bố cục. Task ngắn và ticket dài chỉ khác số workstream và số file được bật.

```text
tasks/<task-id>/                 task-id: <tracker>-<số ticket> hoặc tên ngắn nếu không có ticket
  TICKET.md                      chỉ tạo khi có từ 2 workstream
  decisions.md                   chỉ tạo khi có quyết định áp cho từ 2 workstream
  references/                    nguồn gốc dùng chung: nội dung ticket, note (raw)
  shared/                        script, dữ liệu test, log dùng ở từ 2 workstream
  ws/<ws-name>/                  luôn có, kể cả khi task chỉ có 1 workstream
    goal.md + progress.md        workstream `delivery` (luôn có)
    brief.md                     workstream `investigation`, `verify`, `review`, `test`
    log.md                       tùy chọn
    docs/                        phân tích chi tiết, evidence
      peer-<loại>-result.md      output nguyên văn của Peer
```

- `ws-name` là tên ngắn theo đối tượng công việc, ví dụ `restore-booking`, `alert-mail-sign`. Không dùng số thứ tự làm tên.
- Khi phát sinh workstream mới, chỉ **thêm** thư mục `ws/` và file cấp ticket. Không di chuyển hoặc đổi tên thư mục đã có.
- Khuôn mẫu: [tasks/_templates/](tasks/_templates/). Brief có template riêng theo loại: `brief-<loại>.md`, copy vào workstream với tên `brief.md`.
- Các thư mục `tasks/` tạo trước quy tắc này giữ nguyên bố cục cũ. Không migrate khi người dùng chưa yêu cầu.

### 1a. File chủ của dữ kiện

Mỗi loại dữ kiện có một file chủ. Chỉ file chủ ghi nội dung và trạng thái của dữ kiện đó.

```text
Dữ kiện                                      File chủ
R, AC, DoD, phạm vi của delivery             goal.md
trạng thái hiện tại của R, các bước giao     progress.md
kết luận Q                                   brief.md (investigation)
phán định và hướng sửa C                     brief.md (verify)
đối chiếu tại lượt review, finding F, xử lý  brief.md (review)
kết quả ca T                                 brief.md (test)
quyết định áp cho từ 2 workstream            decisions.md
trạng thái workstream                        đầu brief.md / progress.md
trạng thái ticket, bảng workstream           TICKET.md (chỉ tóm tắt từ file chủ)
output nguyên văn của Peer                   docs/peer-<loại>-result.md
```

- **Chỉ trỏ, không chép.** Nơi khác ghi mã `<ws-name>/<ID>` kèm link, không chép nội dung hoặc trạng thái.
- **Workstream sau trỏ về workstream trước.** Mục của workstream sau có trường `Nguồn: <ws-name>/<ID>`. Workstream trước không ghi trạng thái của workstream sau.
- **Đối chiếu khác trạng thái.** Kết quả đối chiếu R trong review hoặc test là quan sát tại lượt đó. Trạng thái hiện tại của R chỉ nằm ở `progress.md`.
- **Thứ tự cập nhật.** Cập nhật file chủ trước, `TICKET.md` sau. Khi review hoặc test làm đổi trạng thái R, Lead cập nhật `progress.md` của workstream `delivery`, rồi `TICKET.md`. Cập nhật khi có tiến triển hoặc quyết định quan trọng, và trước khi kết thúc phiên.

### 2. Loại workstream

| Loại | Dùng khi | File chính | Điều kiện xong |
|---|---|---|---|
| `delivery` | Sửa code cho ticket, change request, refactor, sau khi điều tra đã xong (xem §2a) | `goal.md` + `progress.md` (luôn tạo) | Đạt AC và Definition of Done |
| `investigation` | Câu hỏi mở cần trả lời bằng evidence | `brief.md` | Có kết luận cho từng câu hỏi, kèm giới hạn xác minh |
| `verify` | Kiểm khẳng định có sẵn (ticket, sheet, team review, tài liệu) đúng hay sai | `brief.md` | Mọi claim có phán định, và có hướng sửa hoặc câu hỏi điều tra; kèm giới hạn xác minh |
| `review` | Review độc lập, đối chiếu code hoặc tài liệu với yêu cầu | `brief.md` | Mọi yêu cầu có kết quả đối chiếu; mọi finding có trạng thái xử lý |
| `test` | E2E, kiểm thử trên môi trường test, dựng bộ test | `brief.md` | Mọi ca test có kết quả |

Mã mục và giá trị kết quả (template trỏ về đây, không liệt kê lại):

```text
Loại           Mã       Giá trị
investigation  Q        câu trả lời kèm nhãn xác minh
verify         C        ĐÚNG / ĐÚNG MỘT PHẦN / SAI / KHÔNG KIỂM ĐƯỢC
review         F        Mở / Đã sửa (commit) / Chấp nhận rủi ro (ai quyết, ngày) / Không phải lỗi (lý do)
review         đối chiếu ĐÁP ỨNG / ĐÁP ỨNG MỘT PHẦN / CHƯA ĐÁP ỨNG / KHÔNG KIỂM ĐƯỢC
test           T        OK / NG / N/A / Chưa chạy
delivery       R, AC    trạng thái như workstream
workstream, R  —        Chưa bắt đầu / Đang thực hiện / Đã đáp ứng / Bị chặn (thực thi / xác minh) / Đã bỏ
```

- Nhãn xác minh: mỗi kết luận có đúng một nhãn, ghi trong ngoặc vuông cuối câu, ví dụ `[Suy luận]`.
  - `Đã kiểm`: đọc code, chạy lệnh trên server, tài liệu chính thức.
  - `Probe local`: thử ở môi trường local, chưa chạy trên môi trường đích.
  - `Suy luận`: rút ra từ dữ kiện đã kiểm, chưa kiểm trực tiếp.
  - `Chưa kiểm`: chưa có dữ kiện.
- Mã có phạm vi workstream. Khi nhắc ngoài thư mục workstream (TICKET.md, workstream khác, memory, prompt cho Peer), dùng dạng `<ws-name>/<ID>`. Mã bị bỏ không dùng lại.
- Không đổi loại workstream tại chỗ. Khi kết quả dẫn tới loại việc khác, tạo workstream mới theo §2a.
- `brief.md` không cần người dùng yêu cầu. Tạo khi bắt đầu workstream `investigation`, `verify`, `review` hoặc `test` có kết quả cần giữ lại.

### 2a. Thứ tự workstream cho ticket cần sửa code

Ticket yêu cầu sửa code đi qua các bước sau. Mỗi bước là một workstream riêng.

| Bước | Loại | Nội dung | Khi nào tạo |
|---|---|---|---|
| 1 | `investigation` hoặc `verify` | Yêu cầu mới: `investigation` điều tra hiện trạng và đề xuất cách sửa. Bug, review, claim: `verify` phán định và nêu hướng sửa cho từng claim. Chốt các quyết định cần người dùng | Khi bắt đầu ticket |
| 1b | `investigation` | Chỉ trả lời các claim `verify` ghi "Cần điều tra"; không phán định lại claim | Khi `verify` còn claim "Cần điều tra" |
| 2 | `review` | Review độc lập kết luận điều tra | Khi người dùng yêu cầu |
| 3 | `delivery` | Sửa code, kế hoạch deploy, kiểm chứng; `goal.md` trỏ về `brief.md` của bước 1 (và 1b nếu có) | Sau khi bước 1, 1b và 2 (nếu có) ở trạng thái "Đã đáp ứng" |
| 4 | `review` | Code review cho thay đổi của bước 3 | Khi bước 3 đã có diff; bắt buộc trước khi commit |

```text
yêu cầu          → investigation ─────────────────────────→ delivery → review → commit
bug/review/claim → verify ─┬─ đủ hướng sửa ─────────────────→ delivery → review → commit
                           └─ còn "Cần điều tra" → investigation → delivery → review → commit
```

- Không gộp điều tra vào workstream `delivery`. Không lập `goal.md` khi điều tra chưa xong.
- Không bắt đầu bước sau khi bước trước chưa xong, trừ khi người dùng yêu cầu bỏ qua hoặc làm thẳng bước 3.
- Lead tự quyết tên và loại workstream của mỗi bước. Nếu người dùng chỉ yêu cầu điều tra hoặc kiểm tra, hỏi trước khi chuyển sang sửa code (bước 3).
- Ticket chỉ cần trả lời câu hỏi (không sửa code) chỉ có bước 1.

### 3. Tách hay nối yêu cầu mới

Khi người dùng đưa yêu cầu mới cho task đã có, kiểm tra ba câu:

1. Yêu cầu mới có ACCEPT, test hoặc deploy độc lập được không?
2. Yêu cầu mới có đổi repository hoặc đối tượng chính không?
3. Yêu cầu mới đến từ nguồn khác (note khác của ticket, change request, yêu cầu riêng của người dùng như review, test, điều tra) không?

- Có ít nhất một câu "có": Lead tự tạo workstream mới. Chỉ hỏi người dùng khi việc này đổi mục tiêu hoặc phạm vi đã giao.
- Cả ba câu "không": thêm requirement vào `goal.md` hiện có.
- Khi tạo workstream thứ 2, tạo `TICKET.md` và liệt kê cả workstream đầu tiên.

### 4. TICKET.md và decisions.md

`TICKET.md` là điểm vào của task có từ 2 workstream. File này ghi trạng thái hiện tại, không ghi diễn biến.

- Đầu file: trạng thái tổng và việc còn thiếu để đóng ticket.
- Bảng workstream: WS | Loại | Nguồn yêu cầu | Trạng thái | Kết luận / Next action | Link. Ô "Kết luận / Next action" là tóm tắt 1 câu lấy từ file chủ của workstream (§1a).

`decisions.md` chứa quyết định và bất biến áp cho từ 2 workstream. Đánh mã `T-D1`, `T-D2`... Goal và brief trỏ tới mã này, không chép lại nội dung.

### 5. Goal Contract

`goal.md` của workstream `delivery` xác định mục tiêu và điều kiện hoàn thành.

- Ghi yêu cầu gốc nguyên văn. Phần này không sửa.
- Requirements, quyết định, AC và Definition of Done luôn mô tả **trạng thái hiện tại**. Khi người dùng đổi yêu cầu, viết lại tại chỗ. Không thêm chuỗi "ngoại lệ của ngoại lệ".
- Mỗi requirement có `Nguồn`: mã mục ở brief nguồn (`<ws-name>/C1`, `<ws-name>/Q2`) hoặc yêu cầu của người dùng kèm ngày.
- Definition of Done chia hai nhóm: điều kiện của requirement, và các bước giao (review, commit, MR, deploy, kiểm môi trường) theo mức người dùng chốt.
- Requirement bị bỏ: giữ một dòng gạch, kèm ngày và lý do, ví dụ `~~R5~~ Đã bỏ 2026-11-10: <lý do>`.
- Mỗi thay đổi thêm một dòng vào mục `## Thay đổi` ở **cuối** file: ngày, thay đổi, người quyết.
- Không đổi mục tiêu do phát sinh công việc mới. Chỉ cập nhật khi người dùng đổi yêu cầu.

### 6. Progress, log và brief

`progress.md` theo dõi mức độ đáp ứng goal, không phải nhật ký.

- Đầu file: trạng thái tổng, kết quả còn thiếu để hoàn thành goal, link tới tài liệu liên quan.
- Mục "Các bước giao" ghi các bước cấp workstream: review, commit, MR, deploy, kiểm môi trường. Không lặp các bước này trong khối requirement.
- Mỗi requirement một khối: thay đổi, đã kiểm chứng, chưa kiểm chứng, phần còn thiếu của riêng requirement đó.
- Ghi đè nội dung cũ khi trạng thái đổi. Không thêm đoạn theo ngày.
- Requirement chỉ "Đã đáp ứng" khi đạt điều kiện của requirement đó và AC liên quan. Workstream chỉ "Đã đáp ứng" khi đạt toàn bộ Definition of Done, gồm các bước giao.
- Phân biệt evidence đã xác minh, suy luận, giới hạn phạm vi kiểm tra và thông tin chưa xác minh. Unknown không mặc nhiên là blocker nếu goal cho phép báo cáo giới hạn xác minh.
- Next action phải cụ thể, gắn với requirement hoặc blocker. Phân biệt blocker thực thi và blocker xác minh.
- Chi tiết phân tích, file:line, log và phát hiện ngoài phạm vi để trong `docs/`. Dùng link thay vì sao chép.
- Phân biệt Peer báo xong, Lead đã kiểm tra kết quả của Peer và goal completed. Không đánh đồng hoàn thành thực thi với hoàn thành mục tiêu.
- Mỗi thay đổi trong diff truy về một R hoặc một mục "Thay đổi ngoài R". Thay đổi khác đề xuất của nguồn (rộng hơn, hẹp hơn, khác cách, bỏ một phần) phải ghi lý do và người quyết.
- Mục "Đã làm", "Thay đổi ngoài R" mô tả diff hiện tại so với nhánh gốc, không phải chuỗi các lượt sửa. Hoàn tác hoặc đổi cách làm: viết lại tại chỗ; diễn biến để ở `log.md`.

`log.md` (tùy chọn) chứa diễn biến theo ngày: repository và `session_id` của Peer, quyết định tạm, giả thuyết đã loại, kết quả của lượt cũ. Chỉ thêm vào cuối. Không ai bắt buộc đọc file này khi tiếp tục task.

`brief.md` theo template của loại workstream. Phần kết quả ghi trạng thái hiện tại; viết lại tại chỗ khi kết quả đổi. Phán định, hướng sửa, mức độ và cách sửa của finding trong brief là kết quả Lead đã đánh giá. Khi Lead khác Peer, ghi lý do.

- Mỗi lần chạy lại với tiêu chí, ref hoặc build khác là một lượt, ghi ở trường `Lượt`. Nội dung brief là kết quả của lượt mới nhất. Kết quả cũ và lý do đổi để ở `log.md`.

### 7. Hồ sơ nội bộ của Lead

`tasks/` là hồ sơ làm việc của Lead. Lead tự tạo, cập nhật và đọc các file này.

- Không yêu cầu người dùng đọc, duyệt hoặc chọn file, workstream.
- Việc cần người dùng quyết định phải hỏi trực tiếp trong hội thoại, không chỉ ghi vào file. Ghi quyết định vào file chủ sau khi người dùng trả lời.

### 8. Tiếp tục và hoàn thành

- Thứ tự đọc khi tiếp tục: **TICKET.md → decisions.md** (nếu có) **→ goal.md → progress.md** hoặc **brief.md** của workstream cần làm. Khi cần tiếp tục phiên Peer cũ, lấy `session_id` trong `log.md`.
- Đối chiếu next action với goal. Nếu mâu thuẫn, làm theo goal.
- Trước khi báo hoàn thành một workstream, kiểm tra từng mục (R và AC với `delivery`; Q, C, F hoặc T với brief) đã có kết quả; trả lời trực tiếp yêu cầu gốc kèm evidence và giới hạn xác minh.
- Nếu còn mục chưa đạt, báo rõ phần thiếu hoặc blocker, không tuyên bố hoàn thành.
- **Đóng brief.** Khi workstream có brief chuyển sang "Đã đáp ứng", mỗi việc còn mở ở mục Hệ quả phải có nơi nhận: `decisions.md`, goal của workstream mới, `progress.md` của workstream `delivery`, hoặc "Còn thiếu để đóng ticket" trong `TICKET.md`. Dòng Hệ quả chỉ ghi thêm `→ <nơi nhận>`. Sau đó thay đổi ghi ở nơi nhận; brief chỉ mở lại khi có lượt mới (§6).
- Workstream xong không có nghĩa là ticket xong. Ticket chỉ xong khi mọi workstream trong `TICKET.md` ở trạng thái "Đã đáp ứng" hoặc "Đã bỏ" có lý do.

**Nguyên tắc: TICKET cho biết toàn cảnh. Goal xác định đích đến. Progress và brief phản ánh mức độ hoàn thành.**
