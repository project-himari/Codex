from __future__ import annotations

import os
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

import feedparser
import requests
import yfinance as yf
from openai import OpenAI
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


@dataclass
class Quote:
    symbol: str
    price: float
    change_pct: float
    volume: int
    timestamp: datetime


class MarketDataService:
    def get_quotes(self, symbols: Iterable[str]) -> list[Quote]:
        quotes: list[Quote] = []
        for symbol in symbols:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="1d", interval="5m")
            if hist.empty:
                continue
            latest = hist.iloc[-1]
            first = hist.iloc[0]
            price = float(latest["Close"])
            change_pct = ((price - float(first["Open"])) / float(first["Open"])) * 100
            volume = int(latest["Volume"])
            quotes.append(
                Quote(
                    symbol=symbol,
                    price=price,
                    change_pct=change_pct,
                    volume=volume,
                    timestamp=datetime.now(),
                )
            )
        return quotes

    def get_ranking(self, symbols: Iterable[str]) -> list[Quote]:
        quotes = self.get_quotes(symbols)
        return sorted(quotes, key=lambda q: q.change_pct, reverse=True)


class IrService:
    """EDINETの提出一覧APIを利用した簡易IR取得。"""

    BASE = "https://disclosure.edinet-fsa.go.jp/api/v2/documents.json"

    def get_latest_filings(self) -> list[str]:
        params = {"date": datetime.now().strftime("%Y-%m-%d"), "type": 2}
        try:
            response = requests.get(self.BASE, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            results = data.get("results", [])[:8]
            return [
                f"{r.get('filerName', 'N/A')} - {r.get('docDescription', 'N/A')}"
                for r in results
            ]
        except Exception as exc:
            return [f"IR取得エラー: {exc}"]


class NewsService:
    def get_yahoo_news(self, symbol: str) -> list[str]:
        code = symbol.replace(".T", "")
        # 銘柄ごとの公開RSSが存在しない場合があるため、financeカテゴリを利用
        url = "https://news.yahoo.co.jp/rss/topics/business.xml"
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:8]:
            title = entry.get("title", "")
            if code in title or "株" in title:
                items.append(title)
        return items or [e.get("title", "") for e in feed.entries[:5]]


class AiService:
    def __init__(self) -> None:
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        self.client = OpenAI(api_key=self.api_key) if self.api_key else None

    def summarize(self, symbol: str, news: list[str], ir_items: list[str]) -> str:
        if not self.client:
            return "OPENAI_API_KEY未設定のため、AIサマリーは無効です。"

        prompt = (
            f"銘柄: {symbol}\n"
            "以下を投資助言ではなく情報整理として3点で要約してください。\n"
            f"ニュース: {news}\nIR: {ir_items}\n"
            "出力形式: 1) 事実 2) 市場反応の可能性 3) 監視ポイント"
        )
        try:
            result = self.client.responses.create(
                model=self.model,
                input=prompt,
                max_output_tokens=300,
            )
            return result.output_text
        except Exception as exc:
            return f"AI要約エラー: {exc}"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("株式統合モニター (Windows GUI MVP)")
        self.resize(1280, 860)

        self.market = MarketDataService()
        self.ir = IrService()
        self.news = NewsService()
        self.ai = AiService()

        self.symbols = ["7011.T", "9432.T", "8306.T", "6758.T", "9984.T"]

        root = QWidget()
        self.setCentralWidget(root)
        layout = QGridLayout(root)

        # 上部コントロール
        ctrl_box = QGroupBox("コントロール")
        ctrl = QHBoxLayout(ctrl_box)
        self.symbol_input = QLineEdit(", ".join(self.symbols))
        btn_apply = QPushButton("適用")
        btn_apply.clicked.connect(self.apply_symbols)
        btn_refresh = QPushButton("更新")
        btn_refresh.clicked.connect(self.refresh_all)
        ctrl.addWidget(QLabel("銘柄(カンマ区切り):"))
        ctrl.addWidget(self.symbol_input)
        ctrl.addWidget(btn_apply)
        ctrl.addWidget(btn_refresh)
        layout.addWidget(ctrl_box, 0, 0, 1, 3)

        # 左: ウォッチリスト
        watch_box = QGroupBox("ウォッチリスト")
        watch_layout = QVBoxLayout(watch_box)
        self.watch_list = QListWidget()
        self.watch_list.itemClicked.connect(self.on_symbol_selected)
        watch_layout.addWidget(self.watch_list)
        layout.addWidget(watch_box, 1, 0, 2, 1)

        # 中央: クォート/ランキング
        center_box = QGroupBox("クォート / ランキング")
        center_layout = QVBoxLayout(center_box)
        self.quote_table = QTableWidget(0, 5)
        self.quote_table.setHorizontalHeaderLabels(["銘柄", "価格", "騰落率%", "出来高", "更新時刻"])
        self.rank_table = QTableWidget(0, 3)
        self.rank_table.setHorizontalHeaderLabels(["順位", "銘柄", "騰落率%"]) 
        center_layout.addWidget(self.quote_table)
        center_layout.addWidget(QLabel("ランキング（騰落率）"))
        center_layout.addWidget(self.rank_table)
        layout.addWidget(center_box, 1, 1, 2, 1)

        # 右: IR / ニュース / AI
        right_box = QGroupBox("IR / ニュース / AI")
        right_layout = QVBoxLayout(right_box)
        self.ir_text = QPlainTextEdit()
        self.ir_text.setReadOnly(True)
        self.news_text = QPlainTextEdit()
        self.news_text.setReadOnly(True)
        self.ai_text = QPlainTextEdit()
        self.ai_text.setReadOnly(True)
        btn_ai = QPushButton("AIサマリー更新")
        btn_ai.clicked.connect(self.refresh_ai)
        btn_board = QPushButton("Yahoo掲示板を開く")
        btn_board.clicked.connect(self.open_yahoo_board)
        btn_chart = QPushButton("Yahooチャートを開く")
        btn_chart.clicked.connect(self.open_yahoo_chart)
        right_layout.addWidget(QLabel("最新IR"))
        right_layout.addWidget(self.ir_text)
        right_layout.addWidget(QLabel("ニュース"))
        right_layout.addWidget(self.news_text)
        right_layout.addWidget(btn_ai)
        right_layout.addWidget(self.ai_text)
        right_layout.addWidget(btn_board)
        right_layout.addWidget(btn_chart)
        layout.addWidget(right_box, 1, 2, 2, 1)

        self.statusBar().showMessage("準備完了")
        self._build_menu()

        self.quote_timer = QTimer(self)
        self.quote_timer.timeout.connect(self.refresh_quotes)
        self.quote_timer.start(15000)

        self.rank_timer = QTimer(self)
        self.rank_timer.timeout.connect(self.refresh_ranking)
        self.rank_timer.start(30000)

        self.refresh_all()

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("ファイル")
        act_refresh = QAction("更新", self)
        act_refresh.triggered.connect(self.refresh_all)
        menu.addAction(act_refresh)

    def apply_symbols(self) -> None:
        text = self.symbol_input.text().strip()
        raw = [s.strip() for s in text.split(",") if s.strip()]
        if not raw:
            QMessageBox.warning(self, "入力エラー", "銘柄コードを1つ以上入力してください。")
            return
        self.symbols = [s if s.endswith(".T") else f"{s}.T" for s in raw]
        self.refresh_all()

    def selected_symbol(self) -> str:
        item = self.watch_list.currentItem()
        if item:
            return item.text().split()[0]
        return self.symbols[0]

    def on_symbol_selected(self, _: QListWidgetItem) -> None:
        symbol = self.selected_symbol()
        news = self.news.get_yahoo_news(symbol)
        self.news_text.setPlainText("\n".join(news))

    def refresh_all(self) -> None:
        self.refresh_quotes()
        self.refresh_ranking()
        self.refresh_ir()
        self.on_symbol_selected(QListWidgetItem())

    def refresh_quotes(self) -> None:
        quotes = self.market.get_quotes(self.symbols)
        self.watch_list.clear()
        self.quote_table.setRowCount(len(quotes))
        for row, q in enumerate(quotes):
            self.watch_list.addItem(f"{q.symbol}  {q.price:.1f} ({q.change_pct:+.2f}%)")
            self.quote_table.setItem(row, 0, QTableWidgetItem(q.symbol))
            self.quote_table.setItem(row, 1, QTableWidgetItem(f"{q.price:.1f}"))
            self.quote_table.setItem(row, 2, QTableWidgetItem(f"{q.change_pct:+.2f}"))
            self.quote_table.setItem(row, 3, QTableWidgetItem(f"{q.volume:,}"))
            self.quote_table.setItem(row, 4, QTableWidgetItem(q.timestamp.strftime("%H:%M:%S")))
        if self.watch_list.count() > 0:
            self.watch_list.setCurrentRow(0)
        self.statusBar().showMessage(f"株価更新: {datetime.now().strftime('%H:%M:%S')}")

    def refresh_ranking(self) -> None:
        ranking = self.market.get_ranking(self.symbols)
        self.rank_table.setRowCount(len(ranking))
        for idx, q in enumerate(ranking, start=1):
            self.rank_table.setItem(idx - 1, 0, QTableWidgetItem(str(idx)))
            self.rank_table.setItem(idx - 1, 1, QTableWidgetItem(q.symbol))
            self.rank_table.setItem(idx - 1, 2, QTableWidgetItem(f"{q.change_pct:+.2f}"))

    def refresh_ir(self) -> None:
        items = self.ir.get_latest_filings()
        self.ir_text.setPlainText("\n".join(items))

    def refresh_ai(self) -> None:
        symbol = self.selected_symbol()
        news = self.news_text.toPlainText().splitlines()
        ir_items = self.ir_text.toPlainText().splitlines()[:5]
        text = self.ai.summarize(symbol, news, ir_items)
        self.ai_text.setPlainText(text)

    def open_yahoo_board(self) -> None:
        code = self.selected_symbol().replace(".T", "")
        webbrowser.open(f"https://finance.yahoo.co.jp/quote/{code}.T/bbs")

    def open_yahoo_chart(self) -> None:
        code = self.selected_symbol().replace(".T", "")
        webbrowser.open(f"https://finance.yahoo.co.jp/quote/{code}.T/chart")


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("株式統合モニター")
    app.setStyle("Fusion")

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
