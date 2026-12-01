import os
import re
import traceback
from dataclasses import dataclass, field, asdict
from publish_components.core import InterFace
from qtpy import QtWidgets, QtCore, QtGui
from publish_gui.ui.theme import Color
from publish_core.database.entity import FastSg, SGEntity


class MG:
    @property
    def current_scene(self):
        try:
            import pymel.core as pm
            scene = str(pm.sceneName())
        except:
            scene = ''
        return scene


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





class RomWidget(QtWidgets.QWidget):
    def __init__(self, input_form, parent=None):
        super().__init__(parent)
        self.input_form = input_form
        self.input_form.update({"ma_file": ""})

        main_layout = QtWidgets.QVBoxLayout(self)
        self.ma_widget = QtWidgets.QWidget()
        self.ma_widget.setStyleSheet(STYLESHEET)
        self.select_ma_btn = QtWidgets.QPushButton("选择MA文件")
        self.ma_line = QtWidgets.QLineEdit()
        self.ma_line.setReadOnly(True)
        self.ma_pick_btn = QtWidgets.QPushButton("<<")
        ma_layout = QtWidgets.QHBoxLayout()
        ma_layout.addWidget(self.select_ma_btn)
        ma_layout.addWidget(self.ma_line)
        ma_layout.addWidget(self.ma_pick_btn)
        self.ma_widget.setLayout(ma_layout)
        main_layout.addWidget(self.ma_widget)
        self.on_pick_current()
        self.do_connections()






    def do_connections(self):
        self.ma_pick_btn.clicked.connect(self.on_pick_current)

    def on_pick_current(self):
        scene_path = MG().current_scene
        if scene_path != '':
            self.ma_line.setText(scene_path)
            self.ma_widget.setDisabled(False)
            self.input_form.update({"ma_file": scene_path})

    # def on_pick_workfile(self):
    #     file_paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
    #         self,
    #         "选择主文件",
    #         "C:/",
    #         "所有文件 (*);;"
    #         " (*.png);;"
    #         " (*.bmp);;"
    #         " (*.jpg);"
    #     )
    #
    #     if file_paths:
    #         main_file = file_paths[0].replace('\\', '/')
    #         # self.main_rom_line.add_files([main_file])
    #         self.input_form['main_rom_file'] = main_file

    # def on_pick_other_files(self):
    #     """
    #     文件选择窗口支持一次选择多个 spp / mra
    #     """
    #
    #     file_paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
    #         self,
    #         "选择其他相关文件",
    #         "C:/",
    #         "所有文件 (*);;"
    #         " (*.png);;"
    #         " (*.bmp);;"
    #         " (*.jpg);"
    #     )
    #
    #     if file_paths:
    #         self.other_list.add_files([f.replace('\\', '/') for f in file_paths])

    # def on_main_rom_line_changed(self, file_paths):
    #     self.input_form["main_rom_file"] = [f.replace('\\', '/') for f in file_paths][0]

    # def on_other_files_changed(self, file_paths):
    #     self.input_form["other_rom_files"] = [f.replace('\\', '/') for f in file_paths]


@dataclass
class CompInterface(InterFace):
    submit_form: dict = field(
        default_factory=lambda: {
            "ma_file": "",
        }
    )

    tag_list: list = field(
        default_factory=lambda: [1130, 1129]  # ?
    )

    downstream_dcc_only: str | None = 'Maya'

    def gui_pre_interface(self):
        pass

    def init_ui(self, parent: QtWidgets.QWidget):
        rig_widget = RomWidget(self.input_form)
        publish_layout = QtWidgets.QVBoxLayout(parent.files_group)
        publish_layout.setContentsMargins(0, 0, 0, 0)
        publish_layout.addWidget(rig_widget)
        self.update_version_num(parent)

    #
    # def gui_post_interface(self):
    #     pass


    # @staticmethod
    # def _get_max_rigging_version():
    #     scene_path = MG().current_scene
    #     max_version = ''
    #     if scene_path != '':
    #         pattern = r'^.*\.rigging\.v\d{3}\.ma$'
    #         maya_dir = os.path.dirname(scene_path)
    #         for file in os.listdir(maya_dir):
    #             if re.match(pattern, file):
    #                 version = file.split('.')[-2]
    #                 if version > max_version:
    #                     max_version = version
    #     return max_version
    #
    # @staticmethod
    # def _get_v_number():
    #     scene_path = MG().current_scene
    #     if scene_path != '':
    #         scene_v = int(scene_path.split('.')[-2][1:])
    #         v_number = 'v{:03d}'.format(scene_v)
    #         return v_number



    @staticmethod
    def update_version_num(parent):
        try:
            scene_path = MG().current_scene
            if scene_path != '':
                scene_v = int(scene_path.split('.')[-2][1:])
                v_number = 'v{:03d}'.format(scene_v)
                parent._version_edit.setText(v_number)
        except:
            print(traceback.format_exc())



