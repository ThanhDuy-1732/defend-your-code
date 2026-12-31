# defend-your-code

Skill cho Claude Code: đóng vai người phỏng vấn kỹ thuật đã đọc repo của bạn, rồi hỏi xoáy để tìm ra chỗ bạn tưởng mình hiểu mà chưa hiểu.

- Hỏi trước, giải thích sau. Mỗi lần một câu.
- Đề và đáp án được chốt trước khi bạn trả lời.
- Chấm 0 tới 4, hỏi lại sau 1 đến 45 ngày tuỳ điểm, hoặc ngay khi đoạn code đó đổi.
- Hỏi bằng tiếng Việt, tiếng Anh hoặc cả hai.

## Cần gì

Claude Code, Python 3 và git.

## Cài

```bash
git clone https://github.com/ThanhDuy-1732/defend-your-code.git ~/.claude/skills/defend-your-code
```

Giữ đúng tên thư mục `defend-your-code`. Hoặc cài bằng CLI của [skills.sh](https://skills.sh):

```bash
npx skills add ThanhDuy-1732/defend-your-code
```

## Dùng

```
/defend-your-code [repo] [nhanh | đủ] [luyện | thật] [vi | en]
```

| Tuỳ chọn | Nghĩa |
|---|---|
| `nhanh` (mặc định) / `đủ` | 5 câu / 9 câu |
| `luyện` (mặc định) / `thật` | Nhận xét sau mỗi câu / để tới cuối |
| `vi` / `en` | Một thứ tiếng. Bỏ trống thì xen kẽ |

Gõ `dừng` để sang tổng kết ngay. Skill không tự nhắc lịch, nên tới ngày hỏi lại thì bạn gọi nó.

## Dữ liệu và an toàn

- Điểm, đề và khai báo repo nằm ở `~/.defend-your-code/`, ngoài mọi repo.
- Code được đọc qua `scripts/safe_git.py`: script không ghi vào repo, không gọi mạng, từ chối `.env` và file khoá, che khoá, mật khẩu, email và các từ bạn khai qua `--hide`.
- Phần code đã che vẫn được đưa vào mô hình AI. Bộ che dựa theo mẫu nên có thể sót, đừng coi nó là bảo đảm.
- Repo công ty (`employer`): không đọc code, chỉ hỏi theo lời bạn kể. Bản clone hoặc worktree của repo đó cũng bị từ chối, kể cả khi khai là `private`.
- Việc chặn repo công ty là để tránh làm nhầm, không phải ranh giới bảo mật: agent có quyền chạy lệnh trên máy bạn vẫn có thể đi vòng qua script.

## Chạy test

```bash
python3 tests/try_it.py
```

Test dựng một repo mẫu bịa trong thư mục tạm rồi xoá.

## Giấy phép

[MIT](LICENSE)
