from __future__ import annotations
from dataclasses import dataclass, field, asdict, is_dataclass, fields, asdict
import sys
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any
from pprint import pprint
import inspect
import importlib
from importlib import util
from publish_core.database.entity import SGEntity, get_user, get_all_pp, get_step_short_name
from publish_core.message_utils.message import send_simple_message
from publish_components.core import InterFace
from publish_core.log.core import PublishLog
from oct.pipeline.task_context import TaskContext


class PublishType(Enum):
    DAILY = "Dailies"
    SUBMIT = "Submit"
    PUBLISH = "Publish"


class PublishStatus(str, Enum):
    WAITING = "waiting"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


        



@dataclass(**({"slots": True} if sys.version_info >= (3, 10) else {}))
class PublishCli:

    # core inputs
    user: SGEntity
    task_id: int
    gui:bool

    # core properties
    publish_type: PublishType = PublishType.DAILY

    # read from user inputs
    comment: str | None = None
    publish_tag_id: int | None = None
    version_num: int | None = None
    dcc_file: str | None = None
    runlist: str | None = None
    widget: Any | None = None
    log: PublishLog | None = None
    dcc:str | None = None
    preview_paths: list[str | Path] = field(default_factory=list)
    notify: list[dict] = field(default_factory=list)
    all_active_pp: list[dict] = field(default_factory=list)


    # User inputs derived from stack template, which vary depending on the template.
    input_form: dict[str, Any] = field(default_factory=dict)
    
    # auto build after initial
    task_entity: SGEntity | None = field(init=False, default=None)
    tag_entity: SGEntity | None = field(init=False, default=None)
    interface: InterFace | None = field(init=False, default=None)

    

    def __post_init__(self):
        self.task_entity = SGEntity('Task', self.task_id)


        # build interface based on the step of the task
        # 短名按老工具规则解析（description 优先），镜头 lay 的 short_name 是 'ly'，
        # description 才是 'LAY'，组件目录和版本名都要用 'lay'
        stepname = get_step_short_name(self.task_entity.step)
        if self.task_entity.step.id == 290:
            stepname = 'dyn'

        tc = TaskContext(self.task_id) or TaskContext.from_env()
        task_name = tc.task_name.lower()
        if task_name == 'rigging_nemo':
            stepname = 'rig_nemo'
        if task_name == 'rigging_rom':
            stepname = 'rig_rom'

        # ASB 资产在 mod 环节下分两条线路：
        #   assembly 任务 -> asb_split  拆分发布，把总场景切成多个子资产并提交 Deadline, 最后组装到总场景_all
        #   model    任务 -> asb_build  组装发布，把子资产的 usd 组装回来
        if (stepname == 'mod'
                and self.task_entity.entity.type == 'Asset'
                and self.task_entity.entity.sg_asset_type == 'ASB'):
            if task_name == 'assembly':
                stepname = 'asb_split'
            elif task_name == 'model':
                stepname = 'asb_build'
            else:
                raise RuntimeError(
                    f'ASB 资产的 mod 环节只支持 model / assembly 任务，当前任务: {task_name}'
                )

        # 场次上的 lay 任务是整场次批量 layout 发布，和镜头 lay 分开
        if stepname == 'lay' and self.task_entity.entity.type == 'Sequence':
            stepname = 'seq_lay'

        # 日志库按任务上下文记录；SG 链接字段自带 name，不用额外查询
        task_raw = self.task_entity.raw()
        PublishLog.project = (task_raw.get('project') or {}).get('name', '')
        PublishLog.entity = (task_raw.get('entity') or {}).get('name', '')
        PublishLog.step = stepname

        module_path = f'publish_components.components.{stepname}.interface'
        try:
            module = importlib.import_module(module_path)

        except ModuleNotFoundError as e:
            raise RuntimeError(
                f"Cannot load component interface: {module_path}"
            ) from e
        
        importlib.reload(module)
        
        if not hasattr(module, "CompInterface"):
            raise RuntimeError(
                f"{module_path} missing CompInterface"
            )
        
        
        if not self.gui:
            self.log = PublishLog()
            self.log.info('publish cli initial!!')

            # 组件声明 publish_preview_optional 时，非 Dailies 可以不给预览（如 seq_lay 自动合成镜头拍屏）
            preview_optional = (getattr(module.CompInterface, 'publish_preview_optional', False)
                                and self.publish_type != PublishType.DAILY)
            if not self.publish_tag_id or not self.comment or not (self.preview_paths or preview_optional):
                raise RuntimeError(
                    'In no-gui mode, the publish_tag_id, comment, and preview_paths arguments are required.'
                )

            if self.publish_type != PublishType.DAILY and not self.dcc_file:
                raise RuntimeError('In no-gui Publish mode, the dcc_file argument is required.')

            self.tag_entity = SGEntity('Tag', self.publish_tag_id)
            self.interface = module.CompInterface(
                log=self.log,
                dcc=self.dcc,
                task_entity=self.task_entity,
                submit_type=self.publish_type.value,
                input_form=self.input_form,
                process_data=self.to_dict(),
                dcc_file=self.dcc_file,
            )
        else:
            self.all_active_pp = get_all_pp()
            self.interface = module.CompInterface(log=self.log, task_entity=self.task_entity, submit_type=self.publish_type.value, is_gui=True, ui_parent=self.widget, runlist=self.runlist, dcc=self.dcc)
            if self.interface.downstream_dcc_only and self.publish_type != PublishType.DAILY:
                print("self.interface.downstream_dcc_only: {}".format(self.interface.downstream_dcc_only))
                print("self.dcc: {}".format(self.dcc))
                if self.interface.downstream_dcc_only != self.dcc:
                    raise RuntimeError(f'in the downstream type, publishing of this step must be in the dcc software {self.dcc} with gui')
        
        
    def init_interface_parent(self, widget):
        if not self.interface:
            raise RuntimeError('can not found interface!')
        self.interface.ui_parent = self.widget = widget
        self.interface.gui_init()
        if self.publish_type == PublishType.DAILY:
            self.log.info('publish daily!')
            # widget.files_group.setEnabled(False)


    def form_init(self, publish_tag_id, comment, preview_paths, notify, version_num):
         if not self.interface:
             raise RuntimeError('can not found interface!')
         if len(comment) < 15:
             raise RuntimeError('comment must be longer than 15 characters!')
         self.publish_tag_id = publish_tag_id
         self.tag_entity = SGEntity('Tag', self.publish_tag_id)
         self.comment = comment
         self.notify = notify
         self.version_num = version_num
         self.preview_paths = preview_paths
         self.interface.process_data.update(self.to_dict())
         self.interface.fill_submit_form()


    def to_dict(self):
        process_data = {}
        for field in fields(self):
            k = field.name
            v = getattr(self, k)
            if k == 'all_active_pp':
                continue
            if isinstance(v, SGEntity):
                process_data[k] = v.tiny_raw()
            elif isinstance(v, PublishType):
                process_data[k] = v.value
            elif isinstance(v, PublishLog):
                continue
            elif is_dataclass(v):
                continue
            elif is_dataclass(v):
                continue
            else:
                process_data[k] = v
        return process_data

    @property
    def task(self) -> SGEntity:
        if self.task_entity is None:
            self.task_entity = SGEntity(
                "Task",
                self.task_id
            )

        return self.task_entity
    

    def notify_pp(self):
        if not self.task_entity:
            raise RuntimeError('can not find cli task entity!')
        
        vername = f'{self.task_entity.entity.code}.{get_step_short_name(self.task_entity.step)}.{self.task_entity.content}.{str(self.version_num).zfill(3)}'
        msg_data = {
            'message': self.comment,
            'type': self.publish_type,
            'vname': vername,
            'tname': self.task_entity.content,
            'ename': self.task_entity.entity.code,
        }
        for user_dict in self.notify:
            print(user_dict)
            send_simple_message(msg_data, '来自发布者的提醒', user_dict)



def entity_asdict(obj):
    if isinstance(obj, SGEntity):
        return {
            k: entity_asdict(v)
            for k, v in obj._data.items()
        }
    
    if is_dataclass(obj):
        return {
            f.name: entity_asdict(
                getattr(obj, f.name)
            )
            for f in fields(obj)
        }
    if isinstance(obj, dict):
        return {
            k: entity_asdict(v)
            for k,v in obj.items()
        }
    if isinstance(obj, list):
        return [
            entity_asdict(v)
            for v in obj
        ]
    return obj


if __name__ == "__main__":
    notify_pp = [
        {'id': 419, 'login': 'huiwentong', 'name': '惠文通', 'sg_dingtalk_id': '034822000124675411', 'type': 'HumanUser'}
    ]
    pcli = PublishCli(
        user=get_user(), 
        task_id=143051, 
        input_form={'dcc_file': 'sss', 'test': 'dd'},
        gui=False,
        comment='asdasssssdasd', 
        publish_tag_id=282, 
        dcc_file='cmd', 
        notify=notify_pp,
        preview_paths=['C:/Users/huiwentong/Pictures/873558788-86207417.png'])
    
    # print('?????')
    pcli.log.info('cli初始化完毕')
    pcli.interface.run_in_cli()
    pcli.log.info('cli程序运行完毕！')
    if pcli.interface.all_complete:
        pcli.log.info('全部运行成功！')
        pcli.notify_pp()


    # pprint(entity_asdict(pcli))