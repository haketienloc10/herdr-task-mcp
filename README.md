# qiqi_delegate

`qiqi_delegate` là MCP server điều phối việc từ **Lead** đến **Peer** chạy Codex hoặc Claude trong Herdr. Bạn làm việc với Lead trong workspace điều phối. MCP mở Peer tại Git root của module và trả câu trả lời cuối về Lead. Lead kiểm tra kết quả, tự xử lý vấn đề của Peer và chỉ hỏi bạn khi cần quyết định.

## Yêu cầu

- Python 3.10+, `pip` và `git`.
- Herdr CLI (`herdr`) trong `PATH`, hoặc cấu hình `QIQI_HERDR_BIN`.
- Codex hoặc Claude đã được cấu hình trong Herdr.
- Một workspace điều phối riêng và các Git repository nhận việc.

## Cài đặt

```bash
git clone https://github.com/haketienloc10/herdr-task-mcp.git
cd herdr-task-mcp
python3 -m venv .venv
.venv/bin/python -m pip install .

mkdir -p ../qiqi-control
.venv/bin/python -m qiqi_delegate.install --workspace ../qiqi-control
```

Installer cấu hình MCP trong workspace điều phối:

| File | Vai trò |
|---|---|
| `AGENTS.md`, `CLAUDE.md` | Quy tắc dành cho Lead và quy trình Goal Continuity |
| `tasks/_templates/` | Khuôn mẫu goal, progress, brief, ticket cho hồ sơ nội bộ của Lead; chỉ tạo file còn thiếu |
| `.codex/config.toml`, `.mcp.json` | Cấu hình MCP cho Codex và Claude |
| `repos.yaml` | Danh sách repository được phép nhận việc |
| `agent-routing.yaml` | Route khởi động Peer |
| `.herdr-task-mcp/` | SQLite và trạng thái runtime |

Installer giữ nội dung ngoài vùng quản lý và không sửa repository nhận việc. Sau khi cài đặt, mở lại Codex hoặc Claude **trong workspace điều phối** để nạp cấu hình MCP.

Khi nâng cấp workspace đã có, cài lại package và chạy lại installer với đường dẫn workspace đó để cập nhật quy tắc của Lead.

`AGENTS.md` có hai vùng quản lý: `HERDR-TASK-MCP RULES` và `HERDR-TASK-MCP GOAL CONTINUITY`. Không sửa tay trong hai vùng này, vì installer ghi đè chúng. Sửa nguồn ở `RULES` trong `qiqi_delegate/install.py` và `qiqi_delegate/workspace/goal-continuity.md`, rồi chạy lại installer. Quy tắc riêng của workspace đặt ngoài hai vùng.

Nếu `AGENTS.md` đã có mục `## Goal Continuity` viết tay, installer dừng và không ghi file nào. Đặt mục đó giữa hai dòng marker sau, rồi chạy lại. Installer sẽ thay nội dung giữa hai marker:

```text
<!-- BEGIN HERDR-TASK-MCP GOAL CONTINUITY -->
<!-- END HERDR-TASK-MCP GOAL CONTINUITY -->
```

Nếu cần Herdr session riêng, thêm `--herdr-session dev-session` vào lệnh installer.

Installer đặt `TMPDIR` của MCP server là `~/.qiqi/tmp` và tạo thư mục này. Peer nhận thư mục kết quả của mỗi turn bên dưới đường dẫn đó. Trust thư mục này một lần trong Claude trên mỗi máy; installer không tự trust. Output của installer liệt kê đường dẫn cần trust trong `tmpdirs_to_trust`. Đổi đường dẫn mặc định bằng `--tmp-dir <path>`.

Installer giữ các biến `env` do người dùng thêm vào `qiqi_delegate` trong `.mcp.json` và `.codex/config.toml`, kể cả `TMPDIR` đã đặt sẵn. Installer chỉ ghi lại `QIQI_WORKSPACE_ROOT` và `QIQI_HERDR_SESSION`.

## Cấu hình

Khai báo Git root trong `../qiqi-control/repos.yaml`:

```yaml
repositories:
  - name: backend
    path: ../backend
  - name: frontend
    path: ../frontend
```

`path` tính từ workspace điều phối. Runtime chỉ chấp nhận Git root tồn tại, thuộc phạm vi cho phép và không trùng nhau. Lead truyền giá trị `name` vào `repository`.

Đặt `default_route` trong `../qiqi-control/agent-routing.yaml` để chọn cách mở Peer. Installer tạo file mới với `default_route: claude-balanced`. Nếu file cũ thiếu key này, MCP dùng `claude-balanced` khi có, sau đó dùng route đầu tiên trong YAML nếu thiếu `claude-balanced`. Bạn có thể chọn `codex-balanced` hoặc tên route khác đã cấu hình. Xem [`examples/agent-routing.claude.yaml`](examples/agent-routing.claude.yaml).

## Giao việc

Mở Codex hoặc Claude trong workspace điều phối rồi mô tả việc cần làm. Ví dụ, bạn có thể yêu cầu Lead tìm nguyên nhân lỗi trong `backend` và kiểm tra ảnh hưởng ở `frontend`.

MCP chỉ công bố ba tool:

| Tool | Vai trò |
|---|---|
| `workspace_info` | Trả tên repository, `default_route` và Herdr session |
| `delegate` | Gửi một prompt cho Peer của một repository và chờ câu trả lời cuối |
| `read_response` | Đọc phần tiếp theo của câu trả lời dài theo `turn_id` và `offset` |

Ví dụ một lời gọi `delegate`:

```json
{
  "repository": "backend",
  "prompt": "Tìm nguyên nhân HTTP 429 không được retry. Chỉ đọc source. Trả lời ngắn: kết luận, file:line, phần chưa xác minh."
}
```

Trong lúc Peer chạy, mở Herdr workspace có nhãn `qiqi:<repository>:<turn>` để theo dõi. MCP chờ kết quả trong cùng lời gọi và trả `state`, `agent_response` và `session_id` nếu đã xác định được phiên. Runtime đóng workspace sau lượt thông thường. Khi Lead gửi lại `session_id` cùng repository, runtime mở workspace mới và resume hội thoại Peer. Route hiện tại phải dùng cùng loại agent để resume.

Mỗi lần trả kết quả có tối đa 40.000 byte UTF-8 của câu trả lời, vì Codex và Claude cắt tool result dài. Khi `truncated` là `true`, Lead gọi `read_response` với `turn_id` và `next_offset` cho tới khi `next_offset` là `null`. `total_chars` là tổng số ký tự. SQLite luôn lưu câu trả lời đầy đủ.

Mỗi prompt có tối đa 100.000 byte UTF-8. Khi chỉ cần khảo sát, Lead ghi yêu cầu chỉ đọc trong prompt. Quyền thực tế của Peer do route cấu hình; prompt không phải sandbox.

## Vai trò của Lead

Installer ghi quy tắc của Lead vào `AGENTS.md` và `CLAUDE.md` của workspace điều phối. Theo quy tắc này, Lead:

- Giao mọi việc trong repository đích cho Peer. Lead không tự đọc source, sửa file hoặc chạy lệnh trong repository đích.
- Tự quản lý hồ sơ công việc trong `tasks/`. Bạn không cần đọc các file này; Lead trả lời và hỏi quyết định trực tiếp trong hội thoại.
- Kiểm tra câu trả lời của Peer theo tiêu chí hoàn thành và bằng chứng. Lead không mặc định câu trả lời là đúng.
- Tự xử lý vấn đề của Peer: yêu cầu sửa qua `session_id`, giao Peer mới để xác minh độc lập, hoặc lấy dữ kiện từ repository khác.
- Chỉ hỏi bạn khi cần quyết định: yêu cầu có nhiều cách hiểu, đánh đổi nghiệp vụ hoặc thiết kế, thao tác khó hoàn tác hoặc tác động ra ngoài, việc vượt phạm vi, lỗi môi trường cần thao tác tay.

## Giới hạn và phục hồi

- `delegate` chờ Peer trong cùng MCP call; không chạy background job bền vững.
- Runtime lưu session, câu trả lời và write claim trong SQLite. Không sửa SQLite trực tiếp.
- Bảng TaskGraph trong SQLite của workspace cũ được giữ nguyên và không còn được dùng.

**CAUTION: Không giải phóng write claim khi worker còn chạy.** Hai worker có thể ghi đồng thời vào cùng Git root.

Trước khi phục hồi, kiểm tra Herdr pane, dừng worker và xác nhận worker không còn ghi. Sau đó đọc claim:

```bash
.venv/bin/python -m qiqi_delegate.maintenance show-claim \
  --workspace ../qiqi-control --repository backend
```

Chỉ giải phóng claim bằng đúng `claim_id` đã đọc, sau khi xác nhận worker đã dừng:

```bash
.venv/bin/python -m qiqi_delegate.maintenance release-claim \
  --workspace ../qiqi-control --repository backend \
  --claim-id <claim_id> --worker-termination-confirmed
```

## Kiểm thử

```bash
.venv/bin/python -m pip install '.[test]'
.venv/bin/python -m compileall -q qiqi_delegate
.venv/bin/python -m pytest -q tests-standalone
```

CI chạy trên Python 3.10, 3.12 và 3.13 tại `.github/workflows/qiqi-python.yml`.
