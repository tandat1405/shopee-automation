# Đăng Facebook Affiliate

Page Vintage Crush có ID Graph API `807288362468302`. Hàng đợi dùng file `outputs/facebook-reels/facebook-reels.xlsx`. Lịch sử dùng `data/facebook-affiliate-posted.json`.

## Xem trước

```sh
pip install -r requirements.txt
python -m src.facebook_affiliate --dry-run
```

## Chạy đăng

Đặt `FACEBOOK_AFFILIATE_ID=807288362468302` và `FACEBOOK_AFFILIATE_PAGE_ACCESS_TOKEN` bằng Page access token có quyền đăng cho Page đó. Nếu lưu trong `.env.local`, nạp các biến vào shell trước khi chạy.

```sh
set -a
source .env.local
set +a
python -m src.facebook_affiliate --publish --limit 1
```

Lệnh đăng một mục qua Graph API. Reel dùng URL video, bài thường dùng bốn ảnh. Cả hai đặt link affiliate ở dòng đầu caption. Reel được ghi `submitted` khi Meta đã nhận lệnh. Sau khi xác minh Reel công khai, có thể cập nhật trạng thái bằng ID bài:

```sh
python -m src.facebook_affiliate --confirm ITEM_ID FACEBOOK_POST_ID
```

Mục `needs_review` cho biết lần đăng ảnh chưa có kết quả chắc chắn. Kiểm tra Page trước khi ghi nhận ID hoặc đưa mục trở lại hàng đợi. Giữ file trạng thái trên cùng máy chạy để tránh đăng trùng.

Hai mốc chạy local là 12:37 và 18:37 theo giờ Việt Nam. Mỗi lượt xử lý tối đa một mục. Workflow GitHub Actions trong repo dùng để xem trước.
