"""Path copy for scalar instances of shared masters."""
def isolate(layout,top,spec,w,after):
    paths=[]
    index=0
    for pair in spec["layers"].values():
        layer=layout.find_layer(*pair)
        if layer is None:
            continue
        it=top.begin_shapes_rec(layer)
        while not it.at_end():
            if not it.shape().is_text():
                if after[index]!=w.polys[index]:
                    path=[]
                    for element in it.path():
                        inst=element.inst()
                        if inst.is_regular_array():
                            raise ValueError("individual array element edits need array splitting")
                        path.append((inst.cell_index,str(inst.cplx_trans)))
                    paths.append(path)
                index+=1
            it.next()
    resolved={}
    for path in paths:
        parent=top
        for level,(idx,trans) in enumerate(path):
            prefix=tuple(path[:level+1])
            if prefix in resolved:
                parent=resolved[prefix]
                continue
            children=[i.dup() for i in parent.each_inst()
                      if i.cell_index==idx and str(i.cplx_trans)==trans]
            if len(children)!=1:
                raise ValueError("ambiguous occurrence")
            child=layout.cell(idx)
            if sum(1 for _ in child.each_parent_inst())>1:
                clone=layout.create_cell(layout.unique_cell_name("repair_"+str(idx)))
                clone.copy_shapes(child)
                clone.copy_instances(child)
                clone.prop_id=child.prop_id
                children[0].cell_index=clone.cell_index()
                child=clone
            resolved[prefix]=child
            parent=child
