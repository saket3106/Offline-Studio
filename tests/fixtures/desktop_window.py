"""The test window for Studio Live: run on a hidden Windows desktop by test_desktop_real_window_20261216.py."""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QTabWidget,
                               QTextEdit, QVBoxLayout, QWidget)

app = QApplication([sys.argv[0], "-platform", "windows"])
win = QWidget(); win.setWindowTitle("Budget plan - TestApp"); win.resize(760, 560)
box = QVBoxLayout(win)
status = QLabel("Nothing yet"); box.addWidget(status)
row = QHBoxLayout(); box.addLayout(row)


def button(text, done=None, enabled=True):
    b = QPushButton(text); b.setEnabled(enabled)
    b.clicked.connect(done or (lambda: status.setText(f"{text} was pressed")))
    row.addWidget(b)
    return b


button("Save"); button("Delete"); button("Send message"); button("Export", enabled=False); button("Does nothing", lambda: None)
button("Vanish", lambda: gone.deleteLater()); gone = button("Short lived")


def ask():
    d = QDialog(win); d.setWindowTitle("TestApp"); lay = QVBoxLayout(d)
    lay.addWidget(QLabel("Permanently delete 3 files?")); ok = QPushButton("OK"); ok.clicked.connect(lambda: (status.setText("Files deleted"), d.accept()))
    lay.addWidget(ok); d.open()


button("Clean up", ask)
tick = QCheckBox("Dark mode"); box.addWidget(tick)
name = QLineEdit(); name.setAccessibleName("Name"); box.addWidget(name)
search = QLineEdit("old"); search.setAccessibleName("Search"); box.addWidget(search)
secret = QLineEdit("hunter2"); secret.setAccessibleName("Password"); secret.setEchoMode(QLineEdit.EchoMode.Password); box.addWidget(secret)
code = QLineEdit(); code.setAccessibleName("One-time code"); box.addWidget(code)
tabs = QTabWidget(); box.addWidget(tabs)
long = QTextEdit(); long.setAccessibleName("Notes"); long.setPlainText("The quarterly budget is 42000 rupees and rent is the largest part of it.\n" + "\n".join(f"Line {i}" for i in range(400)))
tabs.addTab(long, "General")
items = QListWidget(); items.addItems(["Rent", "Food", "Travel"]); tabs.addTab(items, "Lists")
win.show()
QTimer.singleShot(int(sys.argv[1]) * 1000 if len(sys.argv) > 1 else 60000, app.quit)
print(int(win.winId()), flush=True)
app.exec()
