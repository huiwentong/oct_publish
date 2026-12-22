# -*- coding: utf-8 -*-
import os,shutil,traceback
import tempfile
from pathlib import Path
from glob import glob
import pymel.core as pm
import maya.utils as utils
import xgenm as xg
from oct.pipeline import path_acs


def main(submit_data:dict,process_data:dict,parent_widget=None,logger=None):
    """拷贝资产依赖的 XGen 数据和贴图到版本目录，并重新设置引用路径。"""
    def _data_roots(value, project):
        roots = []
        for item in value.split(";"):
            item = item.strip().replace("\\", "/")
            if not item:
                continue
            item = item.replace("${PROJECT}", project.as_posix().rstrip("/") + "/")
            path = project / os.path.expandvars(item)
            if path not in roots:
                roots.append(path)
        return roots


    def collect(folder, prefix, files):
        if not folder.is_dir():
            return False
        found = False
        for path in folder.rglob("*"):
            if path.is_file():
                # XGen 按搜索顺序使用首个匹配的相对路径。
                files.setdefault(prefix / path.relative_to(folder), path)
                found = True
        return found


    def _collect_xgen(workspace, target, palette, palette_path, descriptions, logger):
        project = Path(workspace) / (xg.getAttr("xgProjectPath", palette) or "")
        roots = _data_roots(palette_path, project)
        legacy = Path(workspace) / "xgen" / "collections" / palette
        target = Path(target)
        files = {}

        # Description 可以单独指定数据目录。先收集它自己的文件，再补充 Palette 数据。
        shared_roots = list(roots)
        for name, value in descriptions.items():
            candidates = _data_roots(value, project)
            candidates.extend(root for root in roots if root not in candidates)
            found = False
            for root in candidates:
                if collect(root / name, Path(name), files):
                    found = True
            if not found and legacy not in candidates and collect(legacy / name, Path(name), files):
                logger.warning("XGen %s 使用旧版目录 %s" % (name, legacy))
                if legacy not in shared_roots:
                    shared_roots.append(legacy)

        # 保留 Collection 级共享文件，避免将整个工程目录作为数据复制。
        if not files and legacy not in shared_roots:
            shared_roots.append(legacy)
        for root in shared_roots:
            if not root.is_dir() or root == project or root == Path(workspace):
                continue
            if root.parent.name.lower() != "collections" and not any(
                    (root / name).is_dir() for name in descriptions):
                continue
            for child in root.iterdir():
                if child.name in descriptions:
                    continue
                if child.is_file():
                    files.setdefault(Path(child.name), child)
                elif root.parent.name.lower() == "collections":
                    collect(child, Path(child.name), files)

        if not files:
            raise RuntimeError("未找到 XGen 数据，请检查 xgDataPath 和旧版目录：%s, %s" %
                               (palette_path, legacy))
        resolved_target = target.resolve()
        if any(resolved_target in source.resolve().parents for source in files.values()):
            raise RuntimeError("XGen 源数据位于发布目标中：%s" % target)

        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(target.parent)) as tmp:
            staged = Path(tmp) / "collection"
            for relative, source in files.items():
                dest = staged / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
            previous = None
            if target.is_dir():
                previous = Path(tmp).with_suffix(".previous")
                target.rename(previous)
            try:
                staged.rename(target)
            except Exception:
                if previous is not None:
                    previous.rename(target)
                raise
            if previous is not None:
                shutil.rmtree(previous)
        logger.info("XGen 数据收集完成，共 %d 个文件：%s" % (len(files), target))

    try:
        def process():
            work_space_root = process_data.get("work_space_root")
            version_dir = process_data.get("version_dir")
            v_dir_ma_file = process_data.get("v_dir_ma_file")
            work_space_root = str(work_space_root).replace("\\","/").rstrip("/")
            version_dir = str(version_dir).replace("\\","/").rstrip("/")
            v_dir_ma_file = str(v_dir_ma_file).replace("\\","/")

            palettes = xg.palettes()
            if len(palettes) != 1:
                return u"xgen palette数量不是一个， 请检查"
            palette = palettes[0]
            descriptions = [str(d).split("|")[-1] for d in xg.descriptions(palette) or []]
            target = "{}/xgen/collections/{}".format(version_dir,palette)

            origin_paths = process_data.get("origin_paths") or {}
            origin_paths.setdefault("files", {})
            old_palette_path = xg.getAttr("xgDataPath", str(palette)) or ""
            origin_paths["xgDataPath"] = str(old_palette_path).replace("\\","/")

            description_paths = {
                name: (xg.getAttr("xgDataPath", str(palette), name) or "").replace("\\", "/")
                for name in descriptions
            }
            _collect_xgen(work_space_root, target, str(palette), old_palette_path,
                          description_paths, logger)
            new_xg_data_path = target.rstrip("/") + "/"
            new_proj_path = version_dir.rstrip("/") + "/"
            xg.setAttr("xgDataPath", new_xg_data_path, str(palette))
            xg.setAttr("xgProjectPath", new_proj_path, str(palette))

            for description in descriptions:
                xg.setAttr("xgDataPath", new_xg_data_path, str(palette), description)

            origin_paths["xgDescriptionDataPaths"]=description_paths
            file_dic={}
            for node in pm.ls(type=["file","aiImage"]) or []:
                node_type = pm.nodeType(node)
                image_path = pm.getAttr(node+".computedFileTextureNamePattern") if node_type=="file" else pm.getAttr(node+".filename")
                if not image_path:
                    continue
                image_path = str(image_path).replace("\\","/")
                if image_path.lower().startswith("i:/"):
                    continue
                file_dic[node] = image_path
                origin_paths["files"][node] = image_path

            process_data["origin_paths"] = origin_paths

            source_images = []
            for image_path in file_dic.values():
                paths = glob(image_path.replace("<UDIM>","*")) if "<UDIM>" in image_path else [image_path]
                for path in paths:
                    path = str(path).replace("\\","/")
                    if path not in source_images:
                        source_images.append(path)

            target_dir = "{}/sourceimages_hair".format(version_dir)
            if not os.path.exists(target_dir):
                path_acs.make_dirs(target_dir)

            logger.info(u"开始拷贝毛发贴图，共 {} 个文件".format(len(source_images)))

            for image in source_images:
                if not os.path.isfile(image):
                    logger.warning(u"毛发贴图不存在：{}".format(image))
                    continue

                target_image = "{}/{}".format(target_dir,os.path.basename(image))
                if not os.path.exists(target_image):
                    shutil.copy2(image,target_image)

            for node,image_path in file_dic.items():
                target_path = "{}/{}".format(target_dir,os.path.basename(image_path))
                if pm.nodeType(node) == "file":
                    pm.setAttr(node+".fileTextureName",target_path, type="string")
                else:
                    pm.setAttr(node+".filename",target_path, type="string")

            pm.saveAs(v_dir_ma_file, force=True)
            logger.info(u"XGen DataPath更新：{}".format(new_xg_data_path))
            logger.info(u"XGen ProjectPath更新：{}".format(new_proj_path))
            logger.info(u"Fur依赖拷贝完成：{}".format(version_dir))

        error = utils.executeInMainThreadWithResult(process)
        if error:
            return error
    except Exception:
        return traceback.format_exc()
