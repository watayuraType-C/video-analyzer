# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import filedialog

def select_directory(title="フォルダを選択してください"):
    """Windows標準のフォルダ選択ダイアログを表示し、選択された絶対パスを返します。"""
    try:
        root = tk.Tk()
        root.withdraw()  # メインウィンドウを非表示にする
        root.attributes('-topmost', True)  # 最前面に表示する
        path = filedialog.askdirectory(title=title)
        root.destroy()
        return path if path else ""
    except Exception as e:
        print(f"Error selecting directory: {e}")
        return ""

def select_file(title="ファイルを選択してください", filetypes=None):
    """Windows標準のファイル選択ダイアログを表示し、選択された絶対パスを返します。"""
    if filetypes is None:
        filetypes = [("CSV Files", "*.csv"), ("All Files", "*.*")]
    try:
        root = tk.Tk()
        root.withdraw()  # メインウィンドウを非表示にする
        root.attributes('-topmost', True)  # 最前面に表示する
        path = filedialog.askopenfilename(title=title, filetypes=filetypes)
        root.destroy()
        return path if path else ""
    except Exception as e:
        print(f"Error selecting file: {e}")
        return ""
