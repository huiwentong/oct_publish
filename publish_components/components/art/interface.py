import os
import traceback
from dataclasses import dataclass, field, asdict
from publish_components.core import InterFace
from qtpy import QtWidgets, QtCore, QtGui
from publish_gui.ui.theme import Color
from publish_core.database.entity import FastSg, SGEntity
from oct.pipeline.task_context import TaskContext

STYLESHEET = f'''
QWidget  {{
    background-color: {Color.BG_LIGHT};
    border: 1px solid {Color.BORDER};
    border-radius: 6px;
}}
QPushButton {{
    background-color: {Color.BG_CARD};
}}
'''


class FileListWidget(QtWidgets.QListWidget):
    SUPPORTED_EXTENSIONS = {'.bmp', '.jpg', '.png', ''}

    filesChanged = QtCore.Signal(list)

    MIME_TYPE = "application/x-other-list-item"

    def __init__(self, parent=None, single_mode: bool = False):
        super().__init__(parent)
        # 判断确定是否是单行模式
        self.single_mode = single_mode

        # 支持多选
        self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)

        # 支持拖入
        self.setAcceptDrops(True)

        # 支持拖动
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDrop)
        self.setDefaultDropAction(QtCore.Qt.MoveAction)

        # 右键菜单
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.on_context_menu)

        self.placeholder_text = "拖入/拖出文件，或者点击右侧按钮" if self.single_mode else (
            "其他文件包括: .bmp、 .jpg、 .png 等文件\n\n"
            "添加:  方法1. 选中文件拖入  方法2. 点击 [添加其他文件] \n"
            "移除:  方法1. 选中目标拖出  方法2. 选中文件右键后点击 [移除选中项] "
        )

    def paintEvent(self, event):
        super().paintEvent(event)

        if self.count() > 0:
            return

        painter = QtGui.QPainter(self.viewport())
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing)

        painter.setPen(QtGui.QColor(130, 130, 130))

        font = painter.font()
        font.setPointSize(10)
        painter.setFont(font)

        # 计算文字块尺寸
        metrics = QtGui.QFontMetrics(font)
        lines = self.placeholder_text.split("\n")
        text_width = max(metrics.horizontalAdvance(line) for line in lines)
        line_height = metrics.height()
        text_height = (line_height * len(lines))

        # 稍微增加一点宽度，避免太贴
        text_width += 10

        # 整个文字块居中
        view_rect = self.viewport().rect()
        text_rect = QtCore.QRect(0, 0, text_width, text_height)
        text_rect.moveCenter(view_rect.center())

        # 文字块内部左对齐
        painter.drawText(text_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, self.placeholder_text)
        painter.end()

    def is_supported_file(self, file_path):
        if not file_path:
            return False

        if not os.path.isfile(file_path):
            return False

        ext = os.path.splitext(file_path)[1].lower()

        return ext in self.SUPPORTED_EXTENSIONS

    def get_files(self):
        result = []
        for index in range(self.count()):
            item = self.item(index)
            file_path = item.data(QtCore.Qt.UserRole)
            if file_path:
                result.append(file_path)

        return result

    def add_files(self, file_paths: list):

        current_files = {os.path.normcase(os.path.normpath(path)) for path in self.get_files()}
        changed = False

        if self.single_mode:
            self.clear()
            file_paths = [file_paths[0]]

        for file_path in file_paths:
            if not file_path:
                continue
            file_path = os.path.abspath(os.path.normpath(file_path))
            # if not self.is_supported_file(file_path):
            #     continue

            normalized_path = os.path.normcase(file_path)
            if normalized_path in current_files:
                continue
            item = QtWidgets.QListWidgetItem()
            item.setData(QtCore.Qt.UserRole, file_path)
            item.setToolTip(file_path)
            self.addItem(item)
            current_files.add(normalized_path)
            changed = True

        if changed:
            self.sort_items()
            self.refresh_item_names()
            self.filesChanged.emit(self.get_files())

    def refresh_item_names(self):
        name_count = {}
        if self.single_mode:
            for index in range(self.count()):
                item = self.item(index)
                file_path = item.data(QtCore.Qt.UserRole)
                item.setText(file_path)
                item.setToolTip(file_path)
            return

        for index in range(self.count()):
            item = self.item(index)
            file_path = item.data(QtCore.Qt.UserRole)
            if not file_path:
                continue
            file_name = os.path.basename(file_path)
            key = file_name.lower()
            name_count[key] = (name_count.get(key, 0) + 1)

        for index in range(self.count()):
            item = self.item(index)
            file_path = item.data(QtCore.Qt.UserRole)
            if not file_path:
                continue
            file_name = os.path.basename(file_path)
            key = file_name.lower()
            if name_count.get(key, 0) > 1:
                dir_path = os.path.dirname(file_path)
                display_name = "{}    [{}]".format(file_name, dir_path)
            else:
                display_name = file_name

            item.setText(display_name)
            item.setToolTip(file_path)

    def sort_items(self):
        files = self.get_files()
        files.sort(key=lambda path: (os.path.basename(path).lower(), path.lower()))
        self.clear()

        for file_path in files:
            item = QtWidgets.QListWidgetItem()
            item.setData(QtCore.Qt.UserRole, file_path)
            item.setToolTip(file_path)
            self.addItem(item)
        self.refresh_item_names()

    def dragEnterEvent(self, event):
        mime_data = event.mimeData()
        if mime_data.hasUrls():
            file_paths = [
                url.toLocalFile()
                for url in mime_data.urls()
                if url.isLocalFile()
            ]

            # if any(self.is_supported_file(path) for path in file_paths):
            #     event.acceptProposedAction()
            # else:
            #     event.ignore()
            event.acceptProposedAction()
            return

        if mime_data.hasFormat(self.MIME_TYPE):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasFormat(self.MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        mime_data = event.mimeData()
        if mime_data.hasUrls():
            file_paths = [
                url.toLocalFile()
                for url in mime_data.urls()
                if url.isLocalFile()
            ]
            self.add_files(file_paths)

            event.acceptProposedAction()
            return

        if mime_data.hasFormat(self.MIME_TYPE):
            event.ignore()
            return
        event.ignore()

    def startDrag(self, supportedActions):
        """
        - 如果鼠标最后还在 ListWidget 内：
            不处理
        - 如果拖出 ListWidget：
            从 ListWidget 中移除
        """

        selected_items = self.selectedItems()
        if not selected_items:
            return

        selected_paths = []
        for item in selected_items:
            file_path = item.data(QtCore.Qt.UserRole)
            if file_path:
                selected_paths.append(file_path)

        if not selected_paths:
            return
        mime_data = QtCore.QMimeData()
        mime_data.setData(self.MIME_TYPE, QtCore.QByteArray(b"other-list-items"))
        drag = QtGui.QDrag(self)
        drag.setMimeData(mime_data)
        drag.exec_(QtCore.Qt.MoveAction)
        global_pos = QtGui.QCursor.pos()
        local_pos = self.viewport().mapFromGlobal(global_pos)

        if self.viewport().rect().contains(local_pos):
            return
        self.remove_files(selected_paths)

    def remove_files(self, file_paths):

        normalized_paths = {os.path.normcase(os.path.normpath(path)) for path in file_paths}
        changed = False
        for index in reversed(range(self.count())):
            item = self.item(index)
            file_path = item.data(QtCore.Qt.UserRole)
            if not file_path:
                continue
            normalized_path = os.path.normcase(os.path.normpath(file_path))
            if normalized_path in normalized_paths:
                self.takeItem(index)
                changed = True

        if changed:
            self.refresh_item_names()
            self.filesChanged.emit(self.get_files())

    def on_context_menu(self, pos):
        selected_items = self.selectedItems()
        if not selected_items:
            return
        menu = QtWidgets.QMenu(self)
        remove_action = menu.addAction("移除选中项")
        action = menu.exec_(self.mapToGlobal(pos))
        if action == remove_action:
            self.remove_selected_items()

    def remove_selected_items(self):
        selected_items = self.selectedItems()
        if not selected_items:
            return
        file_paths = []
        for item in selected_items:
            file_path = item.data(QtCore.Qt.UserRole)
            if file_path:
                file_paths.append(file_path)
        self.remove_files(file_paths)


class ArtWidget(QtWidgets.QWidget):
    def __init__(self, input_form, parent=None):
        super().__init__(parent)
        self.input_form = input_form
        self.input_form.update({"main_art_file": "",
                                "other_art_files": [""],
                                })

        main_layout = QtWidgets.QVBoxLayout(self)

        self.main_art_widget = QtWidgets.QWidget()
        self.main_art_widget.setStyleSheet(STYLESHEET)
        self.select_main_art_btn = QtWidgets.QPushButton("选择主文件")
        self.main_art_line = FileListWidget(single_mode=True)
        self.main_art_line.setFixedHeight(35)
        main_art_layout = QtWidgets.QHBoxLayout()
        main_art_layout.addWidget(self.main_art_line)
        main_art_layout.addWidget(self.select_main_art_btn)
        self.main_art_widget.setLayout(main_art_layout)
        main_layout.addWidget(self.main_art_widget)

        self.other_widget = QtWidgets.QWidget()
        self.other_widget.setStyleSheet(STYLESHEET)
        other_layout = QtWidgets.QVBoxLayout(self.other_widget)
        other_header_layout = QtWidgets.QHBoxLayout()
        self.other_title = QtWidgets.QLabel("收集其他文件")
        self.select_other_btn = QtWidgets.QPushButton("添加其他文件")
        other_header_layout.addWidget(self.other_title)
        other_header_layout.addStretch()
        other_header_layout.addWidget(self.select_other_btn)
        other_layout.addLayout(other_header_layout)
        self.other_list = FileListWidget()
        print(str(self.other_list))
        self.other_list.setMinimumHeight(150)
        other_layout.addWidget(self.other_list)
        main_layout.addWidget(self.other_widget)

        self.do_connections()

    def do_connections(self):
        self.select_main_art_btn.clicked.connect(self.on_pick_workfile)
        self.select_other_btn.clicked.connect(self.on_pick_other_files)
        self.main_art_line.filesChanged.connect(self.on_main_art_line_changed)
        self.other_list.filesChanged.connect(self.on_other_files_changed)

    def on_pick_workfile(self):
        file_paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            "选择主文件",
            "C:/",
            "所有文件 (*);;"
            " (*.png);;"
            " (*.bmp);;"
            " (*.jpg);"
        )

        if file_paths:
            main_file = file_paths[0].replace('\\', '/')
            self.main_art_line.add_files([main_file])
            self.input_form['main_art_file'] = main_file

    def on_pick_other_files(self):
        """
        文件选择窗口支持一次选择多个 spp / mra
        """

        file_paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            "选择其他相关文件",
            "C:/",
            "所有文件 (*);;"
            " (*.png);;"
            " (*.bmp);;"
            " (*.jpg);"
        )

        if file_paths:
            self.other_list.add_files([f.replace('\\', '/') for f in file_paths])

    def on_main_art_line_changed(self, file_paths):
        self.input_form["main_art_file"] = [f.replace('\\', '/') for f in file_paths][0]

    def on_other_files_changed(self, file_paths):
        self.input_form["other_art_files"] = [f.replace('\\', '/') for f in file_paths]


@dataclass
class CompInterface(InterFace):
    submit_form: dict = field(
        default_factory=lambda: {
            "main_art_file": True,
            "other_art_files": True,
        }
    )

    tag_list: list = field(
        default_factory=lambda: [971, 1147]
    )

    downstream_dcc_only: str | None = 'Standalone'

    def gui_pre_interface(self):
        pass

    def init_ui(self, parent: QtWidgets.QWidget):
        art_widget = ArtWidget(self.input_form)
        publish_layout = QtWidgets.QVBoxLayout(parent.files_group)
        publish_layout.setContentsMargins(0, 0, 0, 0)
        publish_layout.addWidget(art_widget)
        self.update_version_num(parent)

    def gui_post_interface(self):
        pass

    def update_version_num(self, parent):
        try:
            version_name = parent._version_name_label.text()
            entity_code = version_name.split('.')[0]
            step_short_name = version_name.split('.')[1]
            content = version_name.split('.')[2]

            sg = FastSg().client
            mk2edit_last_version_num = self.get_latest_version(sg, "mk2edit", entity_code, content)
            mk2_last_version_num = self.get_latest_version(sg, "mk2", entity_code, content)

            print("mk2edit_last_version_num : {}".format(mk2edit_last_version_num))
            print("mk2_last_version_num : {}".format(mk2_last_version_num))

            last_version_num = max([mk2edit_last_version_num, mk2_last_version_num])
            if last_version_num:
                v_number = int(last_version_num.split("v")[-1]) + 1
                v_number_str = 'v{:03d}'.format(v_number)
                parent._version_edit.setText(v_number_str)
        except:
            print(traceback.format_exc())

    def get_latest_version(self, sg, project_name, entity_code, content):
        last_version_num = ""

        project = sg.find_one("Project", [["name", "is", project_name]], ["id", "name"])
        if not project:
            print("Project not found: %s" % project_name)
            return last_version_num
        if content in ["design", "concept"]:
            entity = sg.find_one("Asset",
                                 [["project", "is", project],
                                  ["code", "is", entity_code]],
                                 ["id"])
        elif content in ["colorkey", "efxdesign"]:
            entity = sg.find_one("Shot",
                                 [["project", "is", project],
                                  ["code", "is", entity_code]],
                                 ["id"])

        else:
            return last_version_num

        # Step 是站点级实体，只能按 short_name 查，不能带 project 过滤
        step = sg.find_one("Step",
                           [["id", "is", 129]],
                           ["id", "short_name"])
        if not step:
            print("Step id not found: 129")
            return last_version_num

        # step 此时是 {"type": "Step", "id": xx, "short_name": "art"}
        task = sg.find_one("Task",
                           [["project", "is", project],
                            ["entity", "is", entity],
                            ["content", "is", content],
                            ["step", "is", step]],
                           ["sg_last_version"])
        if task and task.get("sg_last_version"):
            name = task["sg_last_version"]["name"]
            last_version_num = name.split('.')[-1]

        return last_version_num
