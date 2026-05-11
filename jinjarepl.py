#!/usr/bin/env python
import ansible.constants
from ansible.plugins.loader import init_plugin_loader

from textual.app import App, ComposeResult
from textual.widgets import TextArea, Button, Static, Input, Pretty, Placeholder, Label, Log, Collapsible,OptionList, DataTable
from textual.containers import Horizontal, Vertical, Grid, VerticalScroll, HorizontalGroup
from rich.table import Table
from textual.screen import Screen
from textual import events, on
import inspect

init_plugin_loader()  # https://github.com/ansible/ansible/issues/83992
from ansible.parsing.dataloader import DataLoader
from ansible.inventory.manager import InventoryManager
from ansible.inventory.manager import InventoryData
from ansible.vars.manager import VariableManager
from ansible.template import Templar, trust_as_template
from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.facts.compat import ansible_facts
import ansible
from ansible._internal._templating._engine import TemplateEngine, TemplateContext
# module_args = dict(filter=dict(type="str", required=False, default="all_ipv4_addresses"))
# module = AnsibleModule(argument_spec=module_args, supports_check_mode=True)

# Filesystem watching:
import asyncio
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import jinjalint
import traceback
import readline
import argparse
import pprint
import ruamel
from pathlib import Path
import jinja2
from jinjalint import output, Colored
import atexit

async def watch_file(filepath:Path):
  """ yields new contents when filepath is modified """
  class FileChangeHandler(FileSystemEventHandler):
    def __init__(self, event:asyncio.Event):
      self.event = event
    def on_any_event(self, fs_event):
      """This is a bit over-eager, but at least it doesn't miss events."""
      self.event.set()

  event = asyncio.Event()
  handler = FileChangeHandler(event)

  observer = Observer()
  observer.schedule(handler, filepath)
  observer.schedule(handler, filepath.parent)
  observer.start()

  try:
    while True:
      try:
        yield filepath.read_text()
      except Exception as e:
        yield str(e)
      finally:
        await asyncio.sleep(0.1)
        await event.wait()
        event.clear()
  except KeyboardInterrupt:
    observer.stop()
  observer.join()
  


class JinjaCompleter:
    def __init__(self) -> None:
        self.matches: "List[str]" = []
    def complete(self, text: str, state: int) -> "Optional[str]":
        print(f"\nCompleting {text} AT {readline.get_begidx()} : {readline.get_endidx()} / {readline.get_line_buffer()}\n")
        if state == 0:
            # compute
            self.matches = []
        try:
            return self.matches[state]
        except IndexError:
            return None


def repl_history_setup():
    """Sets up readline history"""
    DANSABEL_HISTFILE = Path.home() / ".dansabel_history"
    readline.set_auto_history(False)

    def repl_save_history(prev_h_len, histfile):
        new_h_len = readline.get_current_history_length()
        readline.set_history_length(1000)
        DANSABEL_HISTFILE.touch()  # ensure it exists
        readline.append_history_file(new_h_len - prev_h_len, DANSABEL_HISTFILE)

    try:
        readline.read_history_file(DANSABEL_HISTFILE)
        h_len = readline.get_current_history_length()
    except FileNotFoundError:
        h_len = 0
    atexit.register(repl_save_history, h_len, DANSABEL_HISTFILE)

    readline.set_completer(JinjaCompleter().complete)
    readline.parse_and_bind("tab: menu-complete")
    readline.set_completer_delims(" \t\n=,{}[]|()&.+-*/")
    # readline.set_completion_display_matches_hook


def pp_exp_eval(e: Exception, raw_template: str) -> None:
    """pretty-print context for exceptions arising from evaluation,
    example: 1 + 2 | list
    'int' object is not iterable
    locals: {'value': 2}
    loc: /home/notroot/skypuzzler/puzzler-devtools/yoenv/lib/python3.12/site-packages/jinja2/filters.py:1364:return list(value)

    """
    # TemplateExpression.__call__: e.__traceback__.tb_next.tb_frame.f_locals['context']
    # traceback.extract_stack(e.__traceback__.tb_next.tb_next.tb_next.tb_next.tb_next.tb_frame)[-1].line
    # e.__traceback__.tb_next.tb_next.tb_next.tb_next.tb_next.tb_frame.f_locals
    # {'value': 2}
    tb = e.__traceback__
    while ntb := getattr(tb, "tb_next", None):
        tb = ntb
        # print(tb.tb_frame.f_locals)
        # import pdb;pdb.set_trace()
        # print("--"*20)
    ex = traceback.extract_stack(tb.tb_frame)[-1]
    print("locals:\n" + pprint.pformat(tb.tb_frame.f_locals, indent=2))
    where = ex.filename
    what = ex.line
    if ex.filename.startswith("/"):
        where = str(Path(ex.filename).relative_to(Path(".").resolve(), walk_up=True))
    elif ex.filename == "<template>" and not ex.line:
        try:
            what = raw_template.split("\n")[ex.lineno - 2]
        except:
            print("no what in", raw_template, ex.lineno - 2)
    output(Colored(e, "ERROR"))
    output(where, Colored(ex.lineno, "operator"), Colored(what, "string"), sep=":")

import ansible.plugins.loader
import ansible.plugins.vars.host_group_vars
from ansible.inventory.host import Host
from ansible.playbook import Play
from ansible.playbook.task import Task    

loader = DataLoader()
# ansible has a helper class for this:
# if the inventory has a ansible_config_file
# then we should load that
# ansible.cfg: vault_password_file
# ansible.cfg: vault_identity_list
pw=Path("/home/user/.ansiblevaultpass").read_bytes().strip()
pw=ansible.parsing.vault.VaultSecret(_bytes=pw)
loader.set_vault_secrets([('default', pw)])
inventory = InventoryManager(loader=loader, sources=[
  "inventory.yml",  # sources should come from args
])

# TODO: show drop-down with these:
inventory.get_hosts()
variable_manager = VariableManager(loader=loader, inventory=inventory)
#breakpoint()

def repl_gen():
    #raise Exception(inventory.get_hosts())
    """
    facts=ansible.module_utils.facts.ansible_collector.get_ansible_collector(
       all_collector_classes=ansible.module_utils.facts.default_collectors.collectors,
       namespace=ansible.module_utils.facts.namespace.PrefixFactNamespace(namespace_name="ansible",prefix="ansible_")
    ).collect() 
    """
    #variable_manager.set_host_facts('localhost', facts)
    # TODO: get_vars() needs context: Host/Play/etc
    # play=
    # host=
    # task=
    def reset_environment(host:str) -> Templar:
      # TODO technically this would be a good place to expand extra_vars since they *could* depend on other inventory variables from the host-or group-specific files/secrets? we currently don't support expansion in extra_vars.
      templar = Templar(loader=loader, variables=variable_manager.get_vars(
        host=inventory.get_host(host),
      ))
      return templar
    host = None
    # TODO: should reload this
    host = inventory.get_host("localhost")
    #for f in inventory.get_hosts():
    #  host = inventory.get_host(app.hostlist.highlighted_option.prompt)
    #  if host: break
    #raise Exception(host)
    #raise Exception(help(VariableManager))
    lines = yield
    while True:
      templar = reset_environment(app.query_one('#hostlist').highlighted_option.prompt)
      try:
        res = templar.template(trust_as_template(lines))
      except Exception as e:
        res = str(e)
        # TemplateExpression.__call__: e.__traceback__.tb_next.tb_frame.f_locals['context']
        # traceback.extract_stack(e.__traceback__.tb_next.tb_next.tb_next.tb_next.tb_next.tb_frame)[-1].line
        # e.__traceback__.tb_next.tb_next.tb_next.tb_next.tb_next.tb_frame.f_locals
        # {'value': 2}
        tb = e.__traceback__
        while tb:
           ex = traceback.extract_stack(tb.tb_frame)[-1]
           try:
             lo = tb.tb_frame.f_locals
             #  lo = pprint.pformat(tb.tb_frame.f_locals,
             #res += pprint.pformat(lo)
             #res += str('first_marker' in lo)
             if 'first_marker' in lo:
                 #res += f"\n { pprint.pformat(lo['args']) }\n"
                 if 'instance' in lo:
                   #for dn in dir(lo['instance']):
                      #try:
                      #  res += f"     {dn} : { getattr(lo['instance'], dn, "") } \n"
                      #except Exception as eee:
                      #  res += f"!!!!{dn}: " + str(eee)
                   j2_function = lo['instance'].j2_function
                   j2_sig = inspect.signature(lo['instance'].j2_function)
                   #res += str(repr(inspect.signature(lo['instance'].j2_function)))
                   #res += str(dir(inspect.signature(lo['instance'].j2_function)))
                   #es += str(repr(inspect.signature(lo['instance'].j2_function).parameters))
                   params = inspect.signature(lo['instance'].j2_function).parameters
                   # if it is a filter then the first argument is the input from '|':
                   #res += f"\nparams:{ params }\n"
                   posargs = list(lo['args'])
                   defaultargs = []
                   try:
                     boundargs = j2_sig.bind(lo['args'][-1], **lo['kwargs'])
                     boundargs.apply_defaults()
                     filter_args = boundargs.arguments
                   except TypeError as e5:
                     filter_args = {}
                     res+=f"Cannot apply arguments to filter: {e5} {type(e5)}"
                   res += f"""\n
## Evaluation so far:

    { lo['args'][-1] } | { lo['instance'].ansible_name }

## Python code being evaluted:
    { inspect.getsourcefile(j2_function) }:{ inspect.getsourcelines(j2_function)[-1] }:
    { inspect.getcomments(j2_function) or '' }
    { j2_function.__qualname__} (\n"""
                   for n, v in j2_sig.parameters.items():
                      res+= f"        {n}"
                      if not(v.annotation is inspect._empty):
                        res+= f": { v.annotation }"
                      res+= f" = { filter_args.get(n,None) }"
                      res+= f",  #  {v.kind.description}\n"
                   res += "    )"
                   if not (return_annotation := inspect.signature(lo['instance'].j2_function).return_annotation) is inspect._empty:
                     res += " -> " + str(return_annotation)
                   res += "\n"
                   if (docstring := inspect.getdoc(j2_function)):
                     res += f"\"\"\"{ docstring }\"\"\"\n"
           except Exception as ee:
             lo = {}
           #{ inspect.getsourcefile(tb.tb_frame.f_code) }:{ tb.tb_frame.f_lineno }
           #sclines, offset = inspect.getsourcelines(tb.tb_frame.f_code)
           #for i, scline in enumerate(sclines):
           #  res += f"""{offset+i}: {scline}"""
           prev_tb = tb
           tb = getattr(tb, "tb_next", None)
        tb = prev_tb
        res += f"""\nException {type(e)} in: 
        { tb.tb_frame.f_code.co_filename }:{tb.tb_lineno}-{tb.tb_frame.f_lineno}
           """
        e.message = res # adopt debug output as the new message,
        res = e         # but otherwise leave it intact.
      """
        # print(tb.tb_frame.f_locals)
        # import pdb;pdb.set_trace()
        # print("--"*20)
        ex = traceback.extract_stack(tb.tb_frame)[-1]
        print("locals:\n" + pprint.pformat(tb.tb_frame.f_locals, indent=2))
        res += "\n\n"
        res += str(pprint.pformat(tb.tb_frame.f_locals, indent=2))
        where = ex.filename
        what = ex.line
        if ex.filename.startswith("/"):
          where = str(Path(ex.filename).relative_to(Path(".").resolve(), walk_up=True))
        elif ex.filename == "<template>" and not ex.line:
          try:
            what = raw_template.split("\n")[ex.lineno - 2]
          except:
            print("no what in", raw_template, ex.lineno - 2)
        #output(where, Colored(ex.lineno, "operator"), Colored(what, "string"), sep=":")
        res += "\n\n"
        res += str(where)
        res += "\n" + str(ex.lineno)
        res += "\n\n"
        res += str(what)
        """
      lines = yield res

class TextAreaJinja2(TextArea):
  # action_copy() copies to clipboard, we can use it when selection changes (to something not empty), for example.
  # action_paste() -> paste from clipboard
  # action_select_all() -> should maybe have a button to do that, to make it easy to extract
  # would be nice to show line,column number in a Label at the bottom (status line)
  # get_target_document_location(event) lets us pick a token by click. we can then look up docs/type/etc.
  # scroll_cursor_visible(center=True,animate=True) -> when we have a syntax error we can jump to it
  
  # we can make a TextAreaTheme where we override syntax_styles={} to match jinja lexeme operations
  def _on_key(self, event: events.Key) -> None:
     if event.character == '|':
        # so we could check if the preceding charater was space:
        self.insert(' | ')
        #self.move_cursor_relative(columns=1)
        # we could start a newline when people finish a -}} for example
        # tab complete ?
        event.prevent_default()
     # if the character isn't whitespace, and if it was inserted in a whitespace region, we want to recompute

  def on_text_area_changed(self,event:TextArea.Changed,**kw):
    res = self.repl.send(self.text)
    if isinstance(res, Exception):
       # color things red?
       ex = res
       res = str(res)
       self.render_result.styles.border=("round","red")
       self.render_result.border_title=f"{type(ex).__name__}"
       self.render_result.styles.border_title_color='yellow'
       self.render_result.styles.border_subtitle_color='yellow'
       #       self.render_result.styles.border_title_background='yellow'
       self.render_result.styles.border_title_style='bold'
       self.render_result.border_subtitle=f"Put location here"
    else:
       self.render_result.styles.border=None
       if not type(res) in (str,int,float):
         # this can be int, list, dict, etc.
         # particularly for dicts it might be nice to pretty-print them:
         attrs = "\n".join(f"   .{attr} == {repr(getattr(res, attr))}" for attr in dir(res))
         res = str(res) + "\n" + "_" * 20 + "\n" + str(type(res)) + "\n" + attrs
       elif type(res) is not str:
         res = str(res)
    self.render_result.load_text(res)

  def __init__(self, *args, **kwargs):
     super().__init__(*args, **kwargs)
     self.repl = repl_gen()
     next(self.repl)

  def _build_highlight_map(self) -> None:
    """Need to lex self.text and build a per-line set of highlighting artifacts
    translating jinja lexeme tags to tree-sitter
    jinjalint.py:check_str has the logic to fix up the lexemes

    each entry is a TextArea.Highlight Tuple[int,int,str]
    """
    #self._highlights.clear()
    #    self._highlights[0].append( (0, 10, 'punctuation.delimiter') )
    #self._highlights[1].append( (10, 20, 'string') )
    super()._build_highlight_map()
    return
    z  = str(self._highlights)
    if self.placeholder != z:
      self.placeholder = z
      if self.text.endswith("."):
        self.text = 'hello' + self.text
        self.placeholder = self.text
    pass # exit()

class ScreenVariables(Screen):
  BINDINGS = [("escape", "app.pop_screen", "Pop screen")]

  # on label clicked: dismiss(label value) to allow it to be picked up by push_screen_wait()
  # that way clicking on a variable name can insert it in the editor modal

  DEFAULT_CSS = """
     #host_lbl {
       background: white; color: black;
       dock: top; text-align: center; width: 100%;
     }
     VerticalScroll Label {
        background: red;
        background-tint: white 40%;
     }
     .varkey {
        color: blue; background: pink;
        border-right: wide white;
        padding: 0; margin: 0;
        keyline: thin green;
     }
     Pretty { width: auto; margin-right: 1;padding-right: 2;
       border-left: white wide;
     }
  """

  def compose(self) -> ComposeResult:
    """
    self.table = DataTable(zebra_stripes=True)
    self.table.add_columns("Var","Value",)
    vars =  variable_manager.get_vars(host=inventory.get_host('localhost'))
    for k,v in vars.items():
      self.table.add_row(k, v)
    """
    selected = app.query_one('#hostlist').highlighted_option.prompt
    #with Horizontal() as x:
    #  x.styles.align_horizontal='center'
    host_lbl = Label(f"[b]{selected}[/b]    Press [u]Esc[/u] to exit.", id='host_lbl')
    yield host_lbl
    host = inventory.get_host(selected)
    with (HorizontalGroup() as bg,
      VerticalScroll() as vs,):
      #bg.styles.grid_size=(2,2)
      #bg.styles.grid_rows=(10,4)
      #bg.styles.height='100%'
      for k,v in sorted(variable_manager.get_vars(host=host).items()):
        #   x.styles.height="1fr"
        if len(str(v)) < 50:
          with HorizontalGroup():
            #y.styles.background='red'
            lbl = Label(f"{k}", classes="varkey")
            # padding
            pv = Pretty(v)
            if isinstance(v, bool):
              pv.styles.background='#2f5f9f'
              # do we want to style the color based on obj type?
            for i in [pv,]: # ,y
              i.styles.padding=0
              i.styles.margin=0
            yield lbl
            yield pv
            #last = y
        else:
          coll = Collapsible(Pretty(v), title=f"{k}")
          coll.styles.min_height=1
          coll.styles.margin=0
          coll.styles.padding=0
          coll.styles.width='50%' # should probably set it to the longest line in v
          yield coll
          last = coll
    #yield self.table

  async def on_screen_resume(self) -> None:
    await self.recompose()

class JinjaReplApp(App):
  BINDINGS = [
    ("b", "push_screen('screen_variables')", "VariableScreen"),
    ("escape", "push_screen('screen_variables')", "VariableScreen"),
  ]
  def __init__(self, *args, **kwargs):
    self.args = kwargs.pop('args', {})
    super().__init__(*args, **kwargs)
  def on_option_list_option_highlighted(self, evt):
    if evt.option_list is self.hostlist:
      self.grouplist.set_options(
        [h.name for h in inventory.get_host(
               self.hostlist.highlighted_option.prompt
           ).get_groups()]
      )
    #.options
    
    
  def compose(self) -> ComposeResult:
    # input area:
    t = TextAreaJinja2(language="python",show_line_numbers=True,
      compact=True,
    )
    t.border_subtitle="Edit jinja2"
    #t.text = str([x for x in dir(t) if 'high' in x])
    t.text = '''{{1 | password_hash}}'''
    self.t = t
    #t.styles.height='7fr'
    t.styles.width='50%'
    #    t.scroll_cursor_visible=True
    self.render_result = TextArea("hello\n"*100, read_only=True,compact=True)
    t.render_result = self.render_result
    with Horizontal() as x:
      #x.styles.overflow="auto auto"
      x.styles.height='7fr'
      yield t
      yield self.render_result
    with Horizontal() as x:
      self.hbt = Button("highlights")
      yield self.hbt
      # Select hostvars based on:
      hostlist = OptionList(*[h.name for h in inventory.get_hosts()], compact=True, id='hostlist')
      self.hostlist = hostlist
      if (all_hosts := inventory.get_hosts()):
        hostlist.styles.width=6 + max(len(h.name) for h in all_hosts)
      yield hostlist
      # Select hostvars based on:
      if (selected_host := hostlist.highlighted_option):
        self.grouplist = OptionList(*[h.name for h in inventory.get_host(selected_host.prompt).get_groups()], compact=True, id='grouplist')
        self.grouplist.styles.width=6 + max(len(o.prompt) for o in self.grouplist.options)
        yield self.grouplist
      #
      quit_btn = Button("Quit", action="app.quit", compact=True)
      quit_btn.styles.dock='bottom'
      yield quit_btn
  async def watch_file(self):
    async for source in watch_file(self.args.watch):
      if self.t.text != source:
        self.t.text = source
  async def on_button_pressed(self, *a) -> None:
    self.t.text = str(self.t._highlights)
  async def on_mount(self) -> None:
    self.query_one(TextArea).focus()
    self.install_screen(ScreenVariables, name="screen_variables")
    if self.args.watch:
      self.t.read_only = True
      self.run_worker(self.watch_file())



def repl():
    """Old, currently not used"""
    # repl_history_setup()

    loader = DataLoader()
    inventory = InventoryManager(loader=loader, sources=["localhost,"])
    variable_repl_manager = VariableManager(loader=loader, inventory=inventory)
    templar = Templar(loader=loader, variables=variable_repl_manager.get_vars())
    while True:
        try:
            line = input("jinja: ").rstrip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line != readline.get_history_item(readline.get_current_history_length()):
            readline.add_history(line)
        doc = jinjalint.raw_scalar_generator(line, "[STDIN]")
        if jinjalint.check_val(doc, pos_stack=[(0, 0, "[STDIN]" + ":")]):
            continue
        try:
            raw_template = jinjalint.JINJA2_SANDBOX_ENVIRON.compile(line, raw=True)
        except jinja2.exceptions.TemplateAssertionError as e:
            print(f"Line {e.lineno}: Compilation error: {e.message}")
            raw_template = ""
        doc_node = ruamel.yaml.events.ScalarEvent(
            anchor=None,
            tag=None,
            implicit=(True, False),
            value=line,
            style="",
            start_mark=ruamel.yaml.reader.FileMark(
                 "[STDIN]", index=0, column=-1, line=-1
             ),
         )
        if jinjalint.check_str(
             doc_node,
             pos_stack=[(0, 0, "[STDIN]" + ":")],
             wrap_in_jinja_brackets="{" not in line,
         ):
             continue
        # if we just want to run it we can also do templar.template(trust_as_template(line)) here
        with TemplateContext(template_value=line, templar=templar, options=None) as ctx:
            try:
                exp = templar.environment.compile_expression(line)
            except jinja2.exceptions.TemplateSyntaxError as e:
                print(Colored("TEMPLATE SYNTAX ERROR", e.with_traceback(None), 'ERROR'))
                # to_json should be an alias here
                # import pdb;pdb.set_trace()
                #continue
            else:
              try:
                res = exp()
              except TypeError as e:
                print(Colored(e, "ERROR"))
                continue
              except Exception as e:
                 # triggered by eg: "1 + 2 | list" because 2|list fails
                 print('failure calling the exp', type(e))
                 pp_exp_eval(e, raw_template=raw_template)
                 continue
            print("result:\n\t", Colored(repr(exp()), "raw_begin"))
            continue
        print("JINJA2_SANDBOX_ENVIRON")
        # JINJA2_SANDBOX_ENVIRON.compile_templates() # look in templates/
        # JINJA2_SANDBOX_ENVIRON.list_templates(): List[str]
        # JINJA2_SANDBOX_ENVIRON.get_template("myfile")
        # JINJA2_SANDBOX_ENVIRON.from_string(source,globals)
        # JINJA2_SANDBOX_ENVIRON.overlay()

        # https://stackoverflow.com/q/76806078
        # here they do the whole thing
        # they call {{}} convert_bare=True:
        # NB: loader is maybe a parsing/dataloader/DataLoader
        # t = ansible.template.Templar(pdl,variables={'a':'b'})
        # list(t.environment.filters.items())

        # environment.loader.list_templates()->List[str] it can load

        # host_vars = ansible.vars.hostvars.HostVars(inventory, variable_repl_manager, loader)
        # Options = namedtuple('Options', ['connection', 'module_path', 'forks', 'become', 'become_method', 'become_user', 'check'])
        # https://blog.3mdeb.com/2017/2017-06-14-how-to-use-ansible-via-python/
        # f=ansible.module_utils.facts.ansible_collector.get_ansible_collector([])
        # options = Options(connection='local', #module_path='/path/to/mymodules',
        #                  forks=10, become=None, become_method=None, become_user=None, check=False)
        # passwords = dict(vault_pass='secret')

        # t.environment.make_globals({})
        # from cwd:
        # t.environment.loader.list_templates()

        # t.template('{{3+4}}{% for i in [1,2] %}x{%endfor%}')
        # define in template/__init__.py
        try:
          c = jinjalint.JINJA2_SANDBOX_ENVIRON.compile(line, raw=True)
        except Exception as e:
          print(f"Line {e.lineno}: Error compiling: {type(e)}:", e.with_traceback(None))
          continue
        print(type(c), c)
        try:
            print(templar.template(trust_as_template(line)))
        except ansible.errors.AnsibleError as e:
            output(Colored(e, "ERROR"))
        import pdb

        pdb.set_trace()
        print("=" * 40)


if "__main__" == __name__:
    # TODO: --watch: set the input area to read_only=True, update it when file changes
    a_parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="""Interactive Jinja2 REPL""",
    )
    a_parser.add_argument(
      '--watch', type=Path, help="Path to template file, TUI will update when file is modified."
    )
    a_parser.add_argument(
      '--inventory', type=Path, help="Path to Ansible inventory file."
    )
    a_parser.add_argument(
      "-e", "--extra-vars", type=str, help="Set additional variables as VAR=VALUE, like the ansible-playbook option. NB: No support for YAML/JSON or @files yet. These are literals values not subject to expansion, but that should maybe be changed to more closely mirror what ansible-playbook does.",
      action="append",metavar="EXTRA_VARS",default=[],
    )
    args = a_parser.parse_args()
    for ev in args.extra_vars:
      # TODO detect @, YAML, JSON here.
      k, v = ev.split('=')
      variable_manager.extra_vars[k] = v

    if True:
       global app
       app = JinjaReplApp(args=args)
       app.run()

    # repl()
