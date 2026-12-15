# Tiệm Mí Mè trên Facebook và Threads

Workflow Daily Shopee Post trên main gọi `python -m src.mime`. GitHub Actions hẹn 12:15 và 19:15 giờ Việt Nam. Lịch ngoài và nút Run workflow dùng chung lịch sử, chỉ xử lý khung hiện tại theo giờ bắt đầu chạy. Trước 12 giờ không đăng. Từ 12 giờ đến trước 19 giờ đăng 3–4 ảnh. Từ 19 giờ đăng Reel trên Facebook và video trên Threads.

Hai nền tảng dùng chung sản phẩm trong một lượt. Lượt tối loại sản phẩm đã dùng trong ngày. Ưu tiên mã chưa đăng, sau đó mã lâu nhất. Dữ liệu trong data/mime.json là danh mục đã chọn của shop 288217441. Tên được rút gọn để viết caption. Cập nhật danh mục này khi thêm sản phẩm hoặc hết hàng. Workflow này không đọc Google Sheets hoặc tự kiểm tra tồn kho. Không chạy song song lệnh cũ src.main vì lệnh cũ không kiểm tra khung giờ.

Lịch sử data/posted.json lưu lượt trước khi gửi. Nếu trạng thái kết thúc bằng needs_review sau khi workflow dừng, kiểm tra bài thực tế và ID trên nền tảng đó trước khi thử lại. Với facebook_rejected, chạy lại cùng khung giờ sẽ chỉ gửi lại Facebook, giữ nguyên caption. submitted nghĩa là Meta đã nhận Reel, cần kiểm tra kết quả xử lý trên Page.

Nếu Threads gặp lỗi khi gửi, workflow vẫn đăng Facebook và lưu `threads_status` là `needs_review`. Sau đó workflow báo lỗi để kiểm tra Threads. Chạy lại cùng khung giờ sẽ không gửi lại bài đã đăng.
