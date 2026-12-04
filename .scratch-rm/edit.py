import json, sys
def load(t): return json.load(open(f'templates/{t}/template.json'))
def save(t,d):
    with open(f'templates/{t}/template.json','w') as f: json.dump(d,f,indent=2,ensure_ascii=False); f.write('\n')
def kids(e): return e.get('children') if 'children' in e else e.get('elements')
def drop_named(lst,names):
    out=[x for x in lst if x.get('name') not in names]; assert len(out)<len(lst),names; lst[:]=out
def comps(d):
    for L in d['layouts']:
        for c in L['components']: yield L,c
    for m in d['merged_components']:
        for v in m.get('variants') or []: yield None,v
def edit(t, layout_desc, comp_fns, remove_comps=()):
    d=load(t); hits=0
    for L in d['layouts']:
        if any(c['id'] in comp_fns or c['id'] in remove_comps for c in L['components']):
            for lid,desc in layout_desc.items():
                if L['id']==lid: L['description']=desc
            L['components']=[c for c in L['components'] if c['id'] not in remove_comps]
    for _,c in comps(d):
        if c['id'] in comp_fns: comp_fns[c['id']](c); hits+=1
    for m in list(d['merged_components']):
        m['variants']=[v for v in m.get('variants') or [] if v['id'] not in remove_comps]
        if not m['variants'] or m['id'] in remove_comps and not m['variants']:
            d['merged_components'].remove(m)
        elif m['id'] in remove_comps:
            m['id']=m['variants'][0]['id']; m['description']=m['variants'][0]['description']
    save(t,d); print(t,'edited comps',hits)

# executive
edit('executive',{'centered_title_metadata_6418':'A centered title and subtitle layout with soft corner accents and a small date block anchored near the lower right edge.'},{},['bottom_presenter_block'])
# editorial
edit('editorial',{
 'title_slide_with_image_collage_and_footer':'Full-slide layout with a large title and subtitle stack on the left and an overlapping image collage on the right.',
},{},['footer_profile_callout','footer_profile_callout_pv'])
d=load('editorial')
for L in d['layouts']:
    if L['id']=='title_slide_with_image_collage_and_footer_pv06': print('editorial pv06 desc:',L['description'])
# general
def gen(c):
    drop_named(c['elements'],{'attribution_card_group'})
    c['description']='Right aligned content panel containing headline, accent divider and body copy.'
edit('general',{'title_intro':'A clean split presentation layout with a large rounded image card and a structured text panel.'},{'right_text_panel':gen},['attribution_card','attribution_card_pv'])
# momentum
def mom(c):
    drop_named(c['elements'],{'presenter_metadata'}); c['elements'][0]['position']['x']=0
    c['description']='Bottom metadata row with date information aligned left.'
edit('momentum',{'title_with_accent_footer_6891':'Opening cover for executive briefings, strategy decks, and business proposals, with a bold left-aligned title, date metadata, compact branding, and an energetic side accent.'},{'footer_metadata':mom})
# pulse
def pulse_footer(c):
    g=c['elements'][0]; drop_named(g['children'],{'presenter_metadata','instructor_metadata'})
    g['children'][0]['position']['x']=0; g['children'][1]['position']['x']=807.26-471.41
    g['size']['width']=round(g['children'][1]['position']['x']+317.32,2)
    c['description']='Bottom-aligned horizontal collection of label and value pairs for department and course metadata.'
def pulse_band(c):
    g=[x for x in c['elements'][0]['children'] if x.get('name')=='metadata_items'][0]
    drop_named(g['children'],{'metadata_item_1','metadata_item_3'})
    g['children'][0]['position']['x']=0; g['size']['width']=317.32
    c['description']='Dark translucent image overlay supporting an aligned metadata label and value pair near the bottom.'
edit('pulse',{'centered_title_photo_panel_with_side_rail_8960':'Centered title and subtitle above a wide photographic panel, with brand lockup, vertical side rail, and an overlaid metadata pair.'},
     {'metadata_footer':pulse_footer,'image_metadata_band':pulse_band})
# studio
def studio_byline(c):
    drop_named(c['elements'],{'cover_presenter'})
    c['elements'][-1]['position']['y']=10
    c['description']='Small date byline with a persimmon dot near the bottom-left corner.'
edit('studio',{'cover_title_image':'Opening cover for keynotes, pitches, and reports: a bold three-line title, short subtitle and date on the left, with one large rounded photograph filling the right side.',
 'presenter_cover_pv01':'Presenter avatar video cover: dark ink opening slide with a bold title and subtitle on the left, and a tall framed presenter avatar video on the right who welcomes the audience.'},
 {'cover_byline':studio_byline},['pv_cover_byline'])
# civic
def civic(c):
    g=c['elements'][0]; drop_named(g['children'],{'metadata_item_1'})
    g['children'][0]['position']['x']=0; g['children'][1]['position']['x']=786.67-341.22
    g['size']['width']=round(1100.03-341.22,2)
    c['description']='Bottom-aligned collection of evenly spaced metadata pairs for department and institution, each combining a bold editable label with a smaller editable value.'
edit('civic',{},{'metadata_footer':civic})
# horizon
def hor(c):
    f=c['elements'][0]; drop_named(f['children'],{'metadata_row_2'})
    f['size']['height']=round(17.34*2+3.18,2)
edit('horizon',{},{'metadata_rows':hor} )
# mosaic
edit('mosaic',{'asymmetric_image_cover_with_vertical_metadata_5172':'Cover layout with a clipped upper image, oversized lower title, right-aligned summary, and a vertical metadata label along the outer edge.'},{},['lower_right_vertical_label'])
# verdant
def ver(c):
    f=c['elements'][0]; drop_named(f['children'],{'footer_label_value_pair_1'})
    c['description']='A bottom-aligned metadata row containing a label-and-value pair, with a regular label followed by a bold editable value.'
edit('verdant',{'corner_ribbons_with_centered_title_and_footer_metadata_3547':'Minimal cover layout with opposing corner ribbons, centered title and subtitle, a top marker, and a footer metadata field.'},{'footer_metadata_row':ver})
