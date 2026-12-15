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

Lệnh đăng một mục qua Graph API. Reel dùng URL video, bài thường dùng 3–4 ảnh khác nhau. Cả hai đặt link affiliate ở dòng đầu caption. Reel được ghi `submitted` khi Meta đã nhận lệnh. Sau khi xác minh Reel công khai, có thể cập nhật trạng thái bằng ID bài:

```sh
python -m src.facebook_affiliate --confirm ITEM_ID FACEBOOK_POST_ID
```

Mục `needs_review` cho biết một lượt đã giữ chỗ nhưng chưa xác nhận được kết quả. Kiểm tra Page trước khi ghi nhận ID hoặc đưa mục trở lại hàng đợi. Khi Meta trả lỗi từ chối rõ ràng, script giải phóng lượt và giữ mục trong hàng đợi để thử lại.

Đặt ba lượt chạy mỗi ngày theo giờ Việt Nam ở cronjob bên ngoài. Giới hạn đăng là 3 bài/ngày. Cronjob gọi API `workflow_dispatch` của `facebook-affiliate.yml` với body `{"ref":"main"}`. Mỗi lượt dispatch trên `main`, kể cả khi bấm **Run workflow**, đăng tối đa một mục.

Workflow ghi lượt giữ chỗ lên `main` trước khi gọi Meta. Nếu đẩy trạng thái thất bại, lượt dừng. Nếu đã gọi Meta nhưng chưa lưu được kết quả lên `main`, mục giữ trạng thái `needs_review` để kiểm tra trước khi thử lại. Khi workflow đang phụ trách đăng, dùng nút chạy tay trên GitHub Actions để chạy bù qua cùng hàng đợi.

## Tải media từ Shopee

Cài Node.js 22 và Chromium của Playwright để tải media từ file CSV xuất bởi Shopee Affiliate.

```sh
npm install --no-save --no-package-lock playwright@1.62.1
npx playwright install chromium
python -m src.shopee_media /path/to/BatchProductLinks.csv
python -m src.facebook_affiliate --queue /path/to/BatchProductLinks.csv --dry-run
```

Lệnh tải lưu file vào `outputs/shopee-media/<Item Id>/` và in danh sách file theo sản phẩm. Có thể đổi thư mục bằng `--output`. File trùng nội dung dùng cùng một tên SHA-256. Khi Shopee tạm thời không trả media, lệnh dùng lại file đã lưu cho sản phẩm. Lệnh trả mã 1 nếu còn mục thiếu media. Có thể đặt `SHOPEE_BROWSER_CHANNEL=chrome` để dùng Chrome đã cài sẵn.

Các lượt đăng xen kẽ bài ảnh và Reel, kể cả khi sang ngày mới. Lịch sử lưu loại bài trong `kind`. Lượt ảnh ưu tiên sản phẩm chỉ có ảnh. Lượt Reel cần có video. Khi thiếu loại media cần đăng, hàng đợi dừng và giữ sản phẩm cho lần sau. Với CSV chưa có media, downloader tìm video hoặc tối đa bốn ảnh trên Shopee. Nếu Meta từ chối tải video, chỉ chuyển sang ảnh khi bài trước không phải bài ảnh. Nếu kết quả đăng chưa rõ, mục vẫn giữ trạng thái `needs_review`.
