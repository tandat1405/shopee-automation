# Facebook Affiliate Implementation Plan

> Khi triển khai, dùng superpowers:executing-plans hoặc superpowers:subagent-driven-development. Các ô bên dưới theo dõi tiến độ.

**Mục tiêu** — Đăng tối đa hai nội dung Shopee Affiliate mỗi ngày lên Facebook Page từ hàng đợi Excel riêng.

**Kiến trúc** — Lệnh `python -m src.facebook_affiliate` đọc Excel và xử lý hàng đợi theo thứ tự. Luồng dùng chung `FacebookClient` và có trạng thái, lịch chạy riêng. Bài ảnh có thể đăng qua API. Reel có bước gắn link trong giao diện Facebook.

**Công nghệ** — Python 3.11, Excel, `openpyxl`, `requests`, Meta Graph API và GitHub Actions.

## Yêu cầu đã chốt

- Dùng `outputs/facebook-reels/facebook-reels.xlsx` làm hàng đợi ban đầu. Lô hiện tại có 10 sản phẩm với URL MP4 và 10 sản phẩm với bốn URL ảnh.
- Có video thì chuẩn bị Reel. Gắn URL affiliate trong mục **Thêm sản phẩm**. Caption chỉ chứa nội dung Reel.
- Dòng được chọn làm bài thường dùng bốn ảnh khác nhau và kèm URL affiliate.
- Caption viết bằng tiếng Việt, 1–2 câu ngắn, giọng trò chuyện. Chọn một chi tiết sản phẩm hoặc một tình huống sử dụng có căn cứ từ dữ liệu. Tránh tự nhận đã mua, đã dùng hoặc thêm thông tin về giá, ưu đãi và công dụng khi dữ liệu chưa xác nhận.
- Bài ảnh đặt `📍Link mua: <URL affiliate>` trên dòng đầu, xuống dòng rồi đến caption. Reel chỉ dùng 1–2 câu caption. URL affiliate được chuyển riêng để điền vào **Thêm sản phẩm**.
- Tối đa hai nội dung mỗi ngày theo giờ Việt Nam, tính chung Reel và bài thường. Với 20 dòng hợp lệ, cần 10 ngày nếu mỗi ngày hoàn thành hai bài.
- Mã sản phẩm là khóa chống trùng. Giữ riêng thao tác đăng, trạng thái và lịch chạy của Facebook Affiliate với luồng Threads hiện có.

## Các quyết định triển khai

- Dùng `data/facebook-affiliate-posted.json` để giữ ID bài Facebook, ngày đăng và các mục đang chờ xác nhận. Excel là đầu vào của đợt đăng.
- Một Reel đang chờ gắn sản phẩm giữ một suất đăng trong ngày được giao. Chỉ xác nhận đã đăng sau khi người vận hành nhập ID Reel. Nếu hoàn thành sang ngày khác, kiểm tra lại hạn mức ngày thực tế trước khi xuất bản.
- Với bài bốn ảnh, xác minh cơ chế đính kèm ảnh qua tài liệu Meta và Page thử trước khi ghép vào lịch chạy.
- Khi kết quả xuất bản chưa xác định, giữ mục để đối soát bằng Facebook ID hoặc giao diện Page trước khi xử lý lại.

## Chia việc

### 1. Đọc hàng đợi Excel

**File** — `src/facebook_affiliate_queue.py`, `tests/test_facebook_affiliate_queue.py`, `requirements.txt`.

**Bàn giao** — `load_queue(path: Path) -> list[AffiliateItem]`. Mỗi mục gồm mã, tên, link gốc, link affiliate, nội dung tùy chọn, URL video tùy chọn và danh sách URL ảnh theo thứ tự 1–4.

- [ ] Viết test đọc theo tiêu đề cột, giữ ID dạng chuỗi, bỏ qua dòng mẫu chỉ có link, báo rõ dòng thiếu trường bắt buộc và phát hiện mã trùng.
- [ ] Chạy `pytest tests/test_facebook_affiliate_queue.py -q` để xác nhận test mới thất bại, sau đó triển khai và chạy lại.
- [ ] Đọc thử workbook hiện có và xác nhận 20 dòng hợp lệ, chia đúng 10 Reel và 10 bài ảnh.

### 2. Đăng bài Facebook với bốn ảnh

**File** — `src/facebook_client.py`, `tests/test_facebook_client.py`.

**Bàn giao** — `FacebookClient.publish_photo_post(text: str, image_urls: list[str]) -> str`.

- [ ] Xác minh endpoint và quyền cần thiết với tài liệu Meta. Kiểm tra trên Page thử có sẵn khi được phép đăng bài.
- [ ] Viết test gửi đúng thứ tự bốn ảnh, lưu ID bài feed và xử lý lỗi tải ảnh thứ ba trước bước tạo bài feed. Kiểm tra nội dung bắt đầu bằng dòng link mua, tiếp theo là caption, và URL affiliate chỉ xuất hiện một lần. Giữ tương thích với `publish_post` đang dùng.
- [ ] Chạy `pytest tests/test_facebook_client.py tests/test_main.py -q` trước và sau khi triển khai.

### 3. Chuẩn bị Reel có link sản phẩm

**File** — `src/facebook_affiliate_reel.py`, `tests/test_facebook_affiliate_reel.py`.

**Bàn giao** — `prepare_reel(item: AffiliateItem) -> ReelDraft`. Bản chuẩn bị có URL video, caption và URL affiliate cho mục **Thêm sản phẩm**.

- [ ] Viết test caption loại URL affiliate và dòng link mua kể cả khi nội dung Excel có chứa chúng. Kiểm tra link affiliate vẫn có trong trường riêng.
- [ ] Triển khai bước chuẩn bị và hướng dẫn xác nhận ID sau khi gắn sản phẩm và xuất bản trong giao diện Facebook. Chạy `pytest tests/test_facebook_affiliate_reel.py -q`.

### 4. Chạy hàng đợi và chống đăng trùng

**File** — `src/facebook_affiliate.py`, `src/facebook_affiliate_state.py`, `tests/test_facebook_affiliate.py`.

**Bàn giao** — `python -m src.facebook_affiliate --queue PATH --state PATH --dry-run` để xem trước và lệnh xác nhận Reel theo mã sản phẩm và ID Facebook.

- [ ] Viết test hai suất chung cho Reel và bài ảnh, mốc đổi ngày tại `Asia/Ho_Chi_Minh`, chạy lại cùng ngày, xác nhận Reel muộn, trạng thái xuất bản chưa xác định và hàng đợi hết sản phẩm.
- [ ] Triển khai chọn mục theo thứ tự Excel, đọc trạng thái theo Page và mã sản phẩm, lưu trạng thái nguyên tử. Dùng nội dung đã điền trong Excel nếu có. Nếu ô trống, tạo caption theo quy cách 1–2 câu từ thông tin sản phẩm. Chế độ xem trước hiển thị hai mục đủ điều kiện đầu tiên cùng caption mà không gọi Meta.
- [ ] Chạy `pytest tests/test_facebook_affiliate.py -q` trước và sau khi triển khai. Chạy thử với workbook thật và so lại hai mục đầu.

### 5. Tách lịch chạy Facebook Affiliate

**File** — `.github/workflows/facebook-affiliate.yml` và hướng dẫn vận hành gần workflow.

- [ ] Tạo workflow chạy tay với chế độ xem trước mặc định, khóa chạy đồng thời trên cùng Page và ghi lại trạng thái bền vững giữa các lần chạy.
- [ ] Chạy toàn bộ `pytest -q`. Kiểm tra một bài bốn ảnh và một Reel gắn sản phẩm trên Page thử, khi đã có Page và quyền đăng được xác nhận.
- [ ] Bật lịch sau khi chốt giờ đăng theo giờ Việt Nam. Xác minh cấu hình của workflow Threads hiện tại và tránh gửi cùng nội dung lên Facebook từ cả hai workflow.
