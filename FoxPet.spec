# Описание сборки для PyInstaller. Запускать через tools/build.py.

# Части Qt, которые лисёнку не нужны, но занимают много места.
UNUSED = (
    "opengl32sw.dll", "Qt6Pdf.dll", "qpdf.dll", "Qt6Quick", "Qt6Qml", "Qt6VirtualKeyboard",
    "Qt6OpenGL", "Qt6Svg", "qsvg", "Qt6Network", "QtNetwork", "translations",
    "networkinformation", "tls",
)


def needed(entry):
    path = entry[0].replace("\\", "/")
    return not ("PySide6" in path and any(name in path for name in UNUSED))


a = Analysis(
    ["main.py"],
    excludes=["tkinter", "unittest", "pydoc", "PySide6.QtNetwork"],
)
a.binaries = [entry for entry in a.binaries if needed(entry)]
a.datas = [entry for entry in a.datas if needed(entry)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts,
    exclude_binaries=True, name="FoxPet", console=False, icon="build/fox.ico",
)
coll = COLLECT(exe, a.binaries, a.datas, name="FoxPet")
