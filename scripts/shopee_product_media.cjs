const { chromium } = require("playwright");

function cdnUrl(value) {
    if (typeof value !== "string") return false;
    try {
        const url = new URL(value);
        return url.protocol === "https:" &&
            /(^|\.)(susercontent\.com|shopeemobile\.com|shopee\.vn)$/.test(url.hostname);
    } catch {
        return false;
    }
}

function urlsFromProduct(product) {
    const images = (product.images ?? []).map(image => {
        if (typeof image === "string" && /^[a-z\d_-]+$/i.test(image)) {
            return `https://down-vn.img.susercontent.com/file/${image}`;
        }
        return image;
    });
    const videos = (product.video_info_list ?? []).flatMap(video => [
        ...(video.video_list ?? []).map(source => source.url ?? source.video_url),
        video.default_format?.url,
        video.url,
    ]);
    return { images: images.filter(cdnUrl), videos: videos.filter(cdnUrl) };
}

function isProductUrl(value, shopId, itemId) {
    const url = new URL(value);
    if (url.origin !== "https://shopee.vn") return false;
    const path = url.pathname.replace(/\/$/, "");
    return path === `/product/${shopId}/${itemId}` || path.endsWith(`-i.${shopId}.${itemId}`);
}

function isProductResponse(response) {
    const url = new URL(response.url());
    return url.origin === "https://shopee.vn" &&
        /\/api\/v\d+\/(item\/get|pdp\/get_pc)$/.test(url.pathname);
}

async function discover(browser, productUrl, shopId, itemId) {
    const context = await browser.newContext();
    try {
        const page = await context.newPage();
        const responses = [];
        page.on("response", response => {
            if (isProductResponse(response)) {
                responses.push(response.json().catch(() => null));
            }
        });
        const navigation = await page.goto(productUrl, { waitUntil: "domcontentloaded", timeout: 15000 });
        if (!navigation?.ok()) throw new Error(`Shopee HTTP ${navigation?.status()}`);
        if (!isProductUrl(page.url(), shopId, itemId)) {
            throw new Error("Shopee chuyển hướng ra ngoài trang sản phẩm");
        }
        // Product data can arrive after the document loads.
        if (!responses.length) {
            await page.waitForResponse(isProductResponse, { timeout: 5000 }).catch(() => {});
        }
        if (!isProductUrl(page.url(), shopId, itemId)) {
            throw new Error(`Shopee chuyển hướng đến ${new URL(page.url()).pathname}`);
        }
        const payloads = await Promise.all(responses);
        for (const payload of payloads) {
            const product = payload?.data?.item ?? payload?.data;
            if (String(product?.itemid) === itemId && String(product?.shopid) === shopId) {
                const media = urlsFromProduct(product);
                if (media.images.length || media.videos.length) return media;
            }
        }
        const metadata = await page.evaluate(() => {
            const value = key => document.querySelector(`meta[property="${key}"]`)?.content;
            return {
                canonical: value("og:url") ?? document.querySelector('link[rel="canonical"]')?.href,
                images: [value("og:image")],
                videos: [value("og:video:secure_url"), value("og:video")],
            };
        });
        if (metadata.canonical && isProductUrl(metadata.canonical, shopId, itemId)) {
            const images = metadata.images.filter(cdnUrl);
            const videos = metadata.videos.filter(cdnUrl);
            if (images.length || videos.length) return { images, videos };
        }
        const errorCode = payloads.find(payload => Number.isInteger(payload?.error) && payload.error !== 0)?.error;
        if (errorCode) throw new Error(`Shopee trả mã lỗi ${errorCode}`);
        throw new Error("Shopee không trả dữ liệu xác thực được cho sản phẩm");
    } finally {
        await context.close();
    }
}

async function main() {
    const [productUrl, shopId, itemId] = process.argv.slice(2);
    const browser = await chromium.launch({ channel: process.env.SHOPEE_BROWSER_CHANNEL });
    try {
        console.log(JSON.stringify(await discover(browser, productUrl, shopId, itemId)));
    } finally {
        await browser.close();
    }
}

main().catch(error => {
    console.error(error.message.split("\n")[0]);
    process.exitCode = 1;
});
