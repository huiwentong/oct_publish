# -*- coding: utf-8 -*-
"""Qt dialogs that can be called from the publish worker thread."""
import threading

from qtpy import QtCore, QtWidgets


class _DialogInvoker(QtCore.QObject):
    request = QtCore.Signal(object)

    def __init__(self, app):
        super(_DialogInvoker, self).__init__()
        self.moveToThread(app.thread())
        self.request.connect(self._show, QtCore.Qt.QueuedConnection)
        self._dialogs = set()

    def _show(self, data):
        box = QtWidgets.QMessageBox(data['parent'])
        box.setWindowTitle(data['title'])
        box.setText(data['message'])
        buttons = {}
        for label in data['buttons']:
            button = box.addButton(label, QtWidgets.QMessageBox.ActionRole)
            buttons[button] = label
        box.setModal(False)
        box.setWindowModality(QtCore.Qt.NonModal)
        self._dialogs.add(box)

        def on_clicked(button):
            data['result'] = buttons.get(button)
            self._dialogs.discard(box)
            data['event'].set()
            box.close()
            box.deleteLater()

        box.buttonClicked.connect(on_clicked)
        box.show()


_dialog_invokers = {}


def message_dialog(title, message, buttons, parent=None):
    """Show a dialog on the Qt UI thread and wait for the user's choice."""
    app = QtWidgets.QApplication.instance()
    if QtCore.QThread.currentThread() == app.thread():
        box = QtWidgets.QMessageBox(parent)
        box.setWindowTitle(title)
        box.setText(message)
        button_map = {}
        for label in buttons:
            button = box.addButton(label, QtWidgets.QMessageBox.ActionRole)
            button_map[button] = label
        box.exec_()
        return button_map.get(box.clickedButton())

    key = id(app)
    invoker = _dialog_invokers.get(key)
    if invoker is None:
        invoker = _DialogInvoker(app)
        _dialog_invokers[key] = invoker
    data = {
        'title': title, 'message': message, 'buttons': buttons,
        'parent': parent, 'result': None, 'event': threading.Event(),
    }
    invoker.request.emit(data)
    data['event'].wait()
    return data['result']
