# -*- coding: utf-8 -*-
import threading
import traceback

import maya.cmds as cmds
import maya.utils as utils
from qtpy import QtCore, QtGui, QtWidgets

from oct_maya.utils.maya_utils.get_references_in_view import get_visible_references_from_camera


def main(submit_data: dict, process_data: dict, parent_widget=None, logger=None):
    """
    计算各镜头相机能看到的资产，GUI 下弹表格给用户确认 / 修改，Deadline 拆镜头时只加载这些资产
    """
    # 农场机没有 Nemo 许可证和 GPU，Nemo 绑定在农场上不求值、看不到 mesh，可见性只能在本地算。
    # 规则和 lay_seq_output_shot_2024 原来在农场上的剔除一致：镜头相机 nearClipPlane 设 0.1，
    # 帧范围用镜头节点在场次时间线上的 start_f / end_f；未加载的 reference 算不可见。
    # 结果写进 linked_task_info[镜头]['refs_in_view']，由 write_shot_job_info 写进 seq_lay_shots.json。
    # 依赖 check_shot_versions 的 linked_task_info，它没通过时这里不跑（发布已经被它拦住）。
    # CLI 没有界面，直接用算出来的结果。
    # 辅助函数和类都定义在 main 里：CLI 模式只把 main 的函数体和文件顶部的 import 拼进临时脚本。
    try:
        def collect(linked_task_info):
            # Nemo 的变形默认只在 GPU 上，Maya 里的 mesh 停在原点的初始姿势，必须临时打开 .write 才会写回；
            # 没有动画的 Nemo 资产换帧时不会重算，打开 write 后还要 dgdirty 一次，否则 mesh 仍在原点。
            nemo = cmds.ls(type='Nemo') if 'Nemo' in cmds.allNodeTypes() else []
            writes = {n: cmds.getAttr(n + '.write') for n in nemo}
            try:
                for n in nemo:
                    cmds.setAttr(n + '.write', True)
                if nemo:
                    cmds.dgdirty(nemo)
                result = {}
                for shot, info in linked_task_info.items():
                    cam = shot + '_cam'
                    near = cmds.getAttr(cam + '.nearClipPlane')
                    cmds.setAttr(cam + '.nearClipPlane', 0.1)
                    try:
                        result[shot] = sorted(get_visible_references_from_camera(
                            cam, frame_range=(info['start_f'], info['end_f'])))
                    finally:
                        # 只为算可见性临时改，恢复原值
                        cmds.setAttr(cam + '.nearClipPlane', near)
                result['__all__'] = sorted(cmds.file(r, q=True, rfn=True) for r in cmds.file(q=True, r=True) or [])
                return result
            finally:
                for n, w in writes.items():
                    cmds.setAttr(n + '.write', w)

        class RefsDialog(QtWidgets.QDialog):
            """上面每个镜头一行列出所见资产，下面勾选当前选中镜头的资产；勾上的 Deadline 拆镜头时会加载"""

            def __init__(self, refs_in_view, all_refs, frame_ranges, parent=None):
                super().__init__(parent)
                self.setWindowTitle(u'确认各镜头的资产')
                self.shots = sorted(refs_in_view)
                self.all_refs = all_refs
                self.frame_ranges = frame_ranges
                # 选镜头时会改播放范围，关窗口（确认 / 停止 / 关闭）时设成 Camera Sequencer 的整场范围：
                # 这项检查在保存场景之前，export_seq_fbx 会读场次文件的播放范围导整场 fbx。
                # 不恢复打开前的值：用户打开发布工具前的范围本身可能就不对。
                # 用场景里所有镜头节点，不只是这次勾选发布的，播放范围代表整个场次
                shot_nodes = cmds.ls(type='shot')
                seq_start = min(cmds.getAttr(s + '.startFrame') for s in shot_nodes)
                seq_end = max(cmds.getAttr(s + '.endFrame') for s in shot_nodes)
                self.finished.connect(lambda code: cmds.playbackOptions(
                    e=True, min=seq_start, max=seq_end, ast=seq_start, aet=seq_end))
                self.origin = {s: set(r) for s, r in refs_in_view.items()}
                self.current = {s: set(r) for s, r in refs_in_view.items()}
                self.current_shot = None

                tip = QtWidgets.QLabel(u'按镜头相机自动算出的可见资产（只看包围盒，不考虑遮挡，可能偏多）。\n'
                                       u'选中一个镜头，视口会切到它的相机和起始帧，在下面勾选 / 取消它的资产；改过的镜头会标色。')

                # 上：镜头 + 所见资产
                self.table = QtWidgets.QTableWidget(len(self.shots), 2)
                self.table.setHorizontalHeaderLabels([u'镜头', u'所见资产'])
                self.table.verticalHeader().setVisible(False)
                self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
                self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
                self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
                self.table.setWordWrap(True)
                # 交给表头按内容自适应（样式生效后也会重算）；资产列占满剩余宽度，行高随换行变化
                header = self.table.horizontalHeader()
                header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
                header.setStretchLastSection(True)
                self.table.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
                for row, shot in enumerate(self.shots):
                    self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(shot))
                    self.table.setItem(row, 1, QtWidgets.QTableWidgetItem())
                    self.update_row(row)

                # 下：当前镜头的资产勾选列表
                self.title = QtWidgets.QLabel()
                self.search = QtWidgets.QLineEdit()
                self.search.setPlaceholderText(u'搜索资产…')
                self.asset_list = QtWidgets.QListWidget()
                bottom = QtWidgets.QWidget()
                bottom_layout = QtWidgets.QVBoxLayout(bottom)
                bottom_layout.setContentsMargins(0, 0, 0, 0)
                bottom_layout.addWidget(self.title)
                bottom_layout.addWidget(self.search)
                bottom_layout.addWidget(self.asset_list)

                splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
                splitter.addWidget(self.table)
                splitter.addWidget(bottom)

                ok_btn = QtWidgets.QPushButton(u'确认')
                stop_btn = QtWidgets.QPushButton(u'停止提交')
                ok_btn.clicked.connect(self.accept)
                stop_btn.clicked.connect(self.reject)
                btn_layout = QtWidgets.QHBoxLayout()
                btn_layout.addStretch()
                btn_layout.addWidget(ok_btn)
                btn_layout.addWidget(stop_btn)

                layout = QtWidgets.QVBoxLayout(self)
                layout.addWidget(tip)
                layout.addWidget(splitter)
                layout.addLayout(btn_layout)
                self.resize(700, 650)

                self.table.itemSelectionChanged.connect(self.on_shot_selected)
                self.asset_list.itemChanged.connect(self.on_asset_toggled)
                self.search.textChanged.connect(self.filter_assets)
                if self.shots:
                    self.table.selectRow(0)

            @staticmethod
            def display(ref):
                # 去掉 reference 节点的 RN 后缀，就是命名空间，和大纲里看到的一致
                return ref[:-2] if ref.endswith('RN') else ref

            def update_row(self, row):
                shot = self.shots[row]
                self.table.item(row, 1).setText(', '.join(sorted(self.display(r) for r in self.current[shot])))
                # 不用背景色：选中行的高亮和 Maya 的样式表都会盖住它；文字标记在任何状态下都看得到
                changed = self.current[shot] != self.origin[shot]
                shot_item = self.table.item(row, 0)
                shot_item.setText(shot + u'（已改）' if changed else shot)
                font = shot_item.font()
                font.setBold(changed)
                for col in (0, 1):
                    item = self.table.item(row, col)
                    item.setFont(font)
                    item.setData(QtCore.Qt.ForegroundRole, QtGui.QColor(255, 160, 40) if changed else None)

            def on_shot_selected(self):
                rows = self.table.selectionModel().selectedRows()
                if rows:
                    self.current_shot = self.shots[rows[0].row()]
                    refs = self.current[self.current_shot]
                    self.title.setText(u'{0} 的资产（勾上 = 拆镜头时加载）'.format(self.current_shot))
                    # 只在切换镜头时排序（勾上的在前），勾选过程中列表不跳
                    self.asset_list.blockSignals(True)
                    self.asset_list.clear()
                    # 按显示名排，按 RN 节点名排会把 xiaogui_b1 排到 xiaogui_b 前面
                    for ref in sorted(self.all_refs, key=lambda r: (r not in refs, self.display(r))):
                        item = QtWidgets.QListWidgetItem(self.display(ref))
                        item.setData(QtCore.Qt.UserRole, ref)
                        item.setFlags(QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsEnabled)
                        item.setCheckState(QtCore.Qt.Checked if ref in refs else QtCore.Qt.Unchecked)
                        self.asset_list.addItem(item)
                    self.asset_list.blockSignals(False)
                    self.filter_assets(self.search.text())
                    self.look_through(self.current_shot)

            def look_through(self, shot):
                # 切到最后操作过的模型视口，没有就取第一个可见的模型视口；播放范围设成镜头范围并跳到起始帧
                # （关窗口时设回 Camera Sequencer 的整场范围）
                try:
                    panel = cmds.getPanel(withFocus=True)
                    if cmds.getPanel(typeOf=panel) != 'modelPanel':
                        panels = [p for p in cmds.getPanel(visiblePanels=True) or []
                                  if cmds.getPanel(typeOf=p) == 'modelPanel']
                        panel = panels[0] if panels else None
                    if panel:
                        cmds.lookThru(panel, shot + '_cam')
                    start, end = self.frame_ranges[shot]
                    cmds.playbackOptions(e=True, min=start, max=end, ast=start, aet=end)
                    cmds.currentTime(start, edit=True)
                except Exception:
                    # 切视口只是辅助核对，失败不影响确认
                    traceback.print_exc()

            def on_asset_toggled(self, item):
                refs = self.current[self.current_shot]
                if item.checkState() == QtCore.Qt.Checked:
                    refs.add(item.data(QtCore.Qt.UserRole))
                else:
                    refs.discard(item.data(QtCore.Qt.UserRole))
                self.update_row(self.shots.index(self.current_shot))

            def filter_assets(self, text):
                for i in range(self.asset_list.count()):
                    item = self.asset_list.item(i)
                    item.setHidden(text.lower() not in item.text().lower())

            def selected(self):
                return {shot: sorted(self.current[shot]) for shot in self.shots}

        class Invoker(QtCore.QObject):
            """在 Qt 主线程开非模态对话框（照 dialogs.DialogInvoker）：检查线程等结果，用户还能操作 Maya 看镜头"""

            request = QtCore.Signal(object)

            def __init__(self):
                super().__init__()
                self.moveToThread(QtWidgets.QApplication.instance().thread())
                self.request.connect(self.show, QtCore.Qt.QueuedConnection)

            def show(self, data):
                dialog = RefsDialog(data['refs_in_view'], data['all_refs'], data['frame_ranges'], data['parent'])
                data['dialog'] = dialog  # 持有引用，免得对话框被回收

                def done(code):
                    data['result'] = dialog.selected() if code == QtWidgets.QDialog.Accepted else None
                    data['event'].set()
                    dialog.deleteLater()

                dialog.finished.connect(done)
                dialog.show()

        linked_task_info = process_data.get('linked_task_info')
        if linked_task_info:
            refs_in_view = utils.executeInMainThreadWithResult(lambda: collect(linked_task_info))
            all_refs = refs_in_view.pop('__all__')
            if parent_widget:
                invoker = Invoker()
                data = {'refs_in_view': refs_in_view, 'all_refs': all_refs, 'parent': parent_widget,
                        'frame_ranges': {s: (info['start_f'], info['end_f']) for s, info in linked_task_info.items()},
                        'result': None, 'event': threading.Event()}
                invoker.request.emit(data)
                data['event'].wait()
                confirmed = data['result']
                # 停止提交或直接关掉窗口都拦下
                if confirmed is None:
                    return u"用户停止提交：请检查各镜头的资产后重新发布"
                for shot, refs in confirmed.items():
                    added = sorted(set(refs) - set(refs_in_view[shot]))
                    removed = sorted(set(refs_in_view[shot]) - set(refs))
                    if added or removed:
                        logger.warning(u'用户修改镜头资产 {0}：增加 {1}，去掉 {2}'.format(
                            shot, ' '.join(added) or u'无', ' '.join(removed) or u'无'))
                refs_in_view = confirmed

            for shot, refs in refs_in_view.items():
                linked_task_info[shot]['refs_in_view'] = refs
                logger.info(u'{0} 镜头内资产 {1} 个: {2}'.format(shot, len(refs), ' '.join(refs)))
    except:
        return traceback.format_exc()
