import pytest
from app.chat.engine import _explicit_write_intent, _write_requested


@pytest.mark.parametrize("text", [
    "Tolong buatkan pesanan baru: 2 kopi lewat kanal online.",
    "Buat pesanan baru untuk SKU KOP-001",
    "bikinin order 2 teh tarik",
    "Tambahin stok sabun 10",
    "tambahkan produk baru",
    "Batalkan pesanan ORD-123",
    "ubah status pesanan jadi paid",
    "Ganti jumlahnya jadi 3",
    "Hapus pesanan ORD-9",
    "tandai pesanan ORD-1 sudah dibayar",
    "Masukkan pesanan baru dari marketplace",
    "catat penjualan hari ini",
    "Update status ORD-1 to shipped",
    "Please cancel order ORD-7",
    "Mark ORD-1 as paid",
    "Create an order for two coffees",
    "harga gamis jadikan 400 ribu",
    "harganya diubah jadi 400rb ya",
    "rubah harga gamis ke 400 ribu",
    "naikkan harga gamis 10%",
    "turunin stok rok jadi 20",
    "sembunyikan produk sling bag",
    "nonaktifkan gamis ayla dulu",
    "tolong atur diskonnya jadi 299 ribu",
    "Set the price of the dress to 400000",
])
def test_write_requests_offer_write_tools(text):
    assert _explicit_write_intent(text)


@pytest.mark.parametrize("text", [
    "Pesanan saya yang statusnya paid ada berapa, dan berapa total nilainya?",
    "Produk apa saja yang stoknya habis?",
    "Tampilkan daftar pesanan yang batal",
    "Pesanan masuk hari ini ada berapa?",
    "Ada catatan apa di pesanan ORD-1?",
    "Berapa pesanan yang dibuat minggu ini?",
    "Show me the cancelled orders",
    'Apa arti status "hapus" di laporan?',
    "Penjualan naik berapa persen minggu ini?",
    "Produk mana yang harganya turun?",
    "Berapa harga gamis sekarang?",
])
def test_read_questions_keep_write_tools_hidden(text):
    assert not _explicit_write_intent(text)


def test_a_short_yes_continues_the_users_own_change_request():
    asked = [{"role": "user", "text": "Ubah harga gamis jadi 400 ribu"},
             {"role": "assistant", "text": "Diskonnya Rp319.000, mau ikut disesuaikan?"}]
    assert _write_requested("iya boleh", asked)
    assert _write_requested("Oke, lanjut", asked)
    # Only the user's words count: a yes after a question, or after the assistant suggesting a change, is not enough.
    browsing = [{"role": "user", "text": "Berapa harga gamis?"},
                {"role": "assistant", "text": "Rp379.000. Mau saya ubah harganya?"}]
    assert not _write_requested("iya", browsing)
    assert not _write_requested("iya", [])
    # A long message that only starts with "ya" is judged on its own words.
    assert not _write_requested("ya tapi berapa total pesanan yang masuk minggu ini dan siapa pembeli terbanyaknya?", asked)
