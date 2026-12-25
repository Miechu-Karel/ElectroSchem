"""Cooperative Python AST runtime with hardware APIs, never host eval/exec.

Supports ordinary functions, loops, expressions and local helper modules.
Only explicitly simulated APIs are importable; no host files/network/processes.
"""
import ast
import math
import operator
import re
from pathlib import Path
from dataclasses import dataclass
from app.simulation.gpio_script import GpioScript,gpio_alias


@dataclass
class Function:
    node: object
    globals: dict


class Return(Exception):
    def __init__(self,value): self.value=value


class Break(Exception): pass
class Continue(Exception): pass


class PythonBoard(GpioScript):
    def __init__(self,source,definition,source_path=None):
        if len(source)>100000: raise ValueError("Python source is too large")
        self.tree=ast.parse(source)
        self.pins={a for p in definition.pins if (a:=gpio_alias(p.name))}
        self.physical={p.number:gpio_alias(p.name) for p in definition.pins}
        self.raspberry="Raspberry Pi" in definition.name and "Pico" not in definition.name
        self.env={}; self.locals=[]; self.global_names=[]
        self.states={}; self.inputs={}; self.pwm={}; self.time=0.; self.wake=0.; self.steps=0
        self.board_numbering=False; self.bus_write=None; self.bus_read=None; self.spi_transfer=None; self.uart_write=None; self.serial=""
        self.uart_objects=[]
        self.stdin=[]; self.waiting_input=False
        self.edges={}; self.edge_flags=set(); self.edge_levels={}; self.edge_tasks=[]
        self.gpio_mode=None
        self.root=Path(source_path).resolve().parent if source_path else None
        self.modules={}; self.lcds={}; self.depth=0
        for node in ast.walk(self.tree):
            if isinstance(node,(ast.ClassDef,ast.Lambda,ast.AsyncFunctionDef,ast.Await,ast.Yield,ast.YieldFrom)):
                raise ValueError("Unsupported Python syntax: "+type(node).__name__)
            if isinstance(node,ast.Attribute) and node.attr.startswith("_"):
                raise ValueError("Private Python attributes are not accessible")
            if isinstance(node,ast.FunctionDef) and (node.decorator_list or node.args.vararg or node.args.kwarg or node.args.kwonlyargs or node.args.posonlyargs):
                raise ValueError("Function decorators and expanded/keyword-only arguments are not supported")
        self.program=self.block(self.tree.body)

    def budget(self):
        self.steps+=1
        if self.steps>10000: raise ValueError("Python program must sleep/yield; instruction limit reached")

    def lookup(self,name):
        if self.locals and name in self.locals[-1]: return self.locals[-1][name]
        if name in self.env: return self.env[name]
        if name in {"range","len","str","int","float","bool","chr","ord","hex","bin","abs","min","max","round","list","tuple","bytes","bytearray","enumerate","zip","print","input"}:
            return ("api",name)
        raise ValueError("Unknown Python variable: "+name)

    def assign(self,target,value):
        if isinstance(value,(str,list,tuple,dict,bytes)) and len(value)>100000: raise ValueError("Python value is too large")
        if isinstance(target,ast.Name):
            scope=self.locals[-1] if self.locals and target.id not in self.global_names[-1] else self.env
            scope[target.id]=value
        elif isinstance(target,(ast.Tuple,ast.List)):
            if len(value)!=len(target.elts): raise ValueError("Unpacking length mismatch")
            for item,part in zip(target.elts,value): self.assign(item,part)
        elif isinstance(target,ast.Subscript):
            # Mutable buffers used by MicroPython peripheral APIs.
            if not isinstance(target.value,ast.Name): raise ValueError("Unsupported buffer assignment")
            buffer=self.lookup(target.value.id)
            if not isinstance(buffer,(list,bytearray,dict)): raise ValueError("Object is not mutable")
            if not isinstance(target.slice,ast.Constant): raise ValueError("Use a constant buffer index")
            buffer[target.slice.value]=value
        else: raise ValueError("Unsupported assignment target")

    def expr(self,node):
        # The runtime uses a generator for calls inside expressions, so sleep
        # in a helper function yields to the simulation rather than blocking Qt.
        raise ValueError("Use cooperative Python expressions")

    def evaluate(self,node):
        self.budget()
        if isinstance(node,ast.Constant): return node.value
        if isinstance(node,ast.Name): return self.lookup(node.id)
        if isinstance(node,(ast.List,ast.Tuple)):
            values=[]
            for item in node.elts: values.append((yield from self.evaluate(item)))
            return values if isinstance(node,ast.List) else tuple(values)
        if isinstance(node,ast.Dict):
            result={}
            for key,value in zip(node.keys,node.values): result[(yield from self.evaluate(key))]=yield from self.evaluate(value)
            return result
        if isinstance(node,ast.Attribute):
            base=yield from self.evaluate(node.value)
            if isinstance(base,dict) and node.attr in base: return base[node.attr]
            if isinstance(base,tuple) and base[0] in {"api","pin","lcd","bus","pwm","spi","uart"}:
                if base == ("api", "sys") and node.attr in {"stdin", "stdout", "stderr"}:
                    return ("api", "sys."+node.attr)
                if base in (("api","math"),("api","micropython")) and node.attr=="const":
                    return ("api","const")
                if base==("api","machine.Pin") or base==("api","Pin"):
                    if node.attr=="IRQ_RISING": return "IRQ_RISING"
                    if node.attr=="IRQ_FALLING": return "IRQ_FALLING"
                if base==("api","math"):
                    if node.attr in {"pi","e","tau","inf"}: return getattr(math,node.attr)
                    if node.attr in {"sin","cos","tan","sqrt","atan2","floor","ceil","fabs","radians","degrees","exp","log","isfinite"}:
                        return ("math",node.attr)
                    raise ValueError("Unsupported math function: "+node.attr)
                if node.attr=="HIGH": return 1
                if node.attr=="LOW": return 0
                if node.attr in {"OUT","IN","BCM","BOARD","PUD_UP","PUD_DOWN","PUD_OFF","PULL_UP","PULL_DOWN","RISING","FALLING","BOTH","UNKNOWN","IRQ_RISING","IRQ_FALLING"}: return node.attr
                if base[0]=="pin" and node.attr in {"is_pressed", "is_active"}:
                    high = bool(self.inputs.get(base[1], self.states.get(base[1]) == 3))
                    return not high if len(base)>2 and base[2] else high
                if base[0]=="lcd" and node.attr in {"cursor_pos","backlight_enabled"}: return self.lcds[base[1]][node.attr]
                if base[0]=="uart" and node.attr=="is_open": return base[1]["opened"]
                if base[0]=="uart" and node.attr=="in_waiting": return len(base[1]["rx"])
                return ("method",base,node.attr)
            if isinstance(base,str) and node.attr in {"format","upper","lower","strip","ljust","rjust","replace"}:
                return ("string",base,node.attr)
            raise ValueError("Unsupported Python attribute: "+node.attr)
        if isinstance(node,ast.Subscript):
            value=yield from self.evaluate(node.value)
            if isinstance(node.slice,ast.Slice):
                parts=[]
                for part in (node.slice.lower,node.slice.upper,node.slice.step): parts.append((yield from self.evaluate(part)) if part else None)
                return value[slice(*parts)]
            return value[(yield from self.evaluate(node.slice))]
        if isinstance(node,ast.UnaryOp):
            value=yield from self.evaluate(node.operand)
            ops={ast.Not:operator.not_,ast.USub:operator.neg,ast.UAdd:operator.pos,ast.Invert:operator.invert}
            return ops[type(node.op)](value)
        if isinstance(node,ast.BinOp):
            left=yield from self.evaluate(node.left); right=yield from self.evaluate(node.right)
            ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod,ast.BitOr:operator.or_,ast.BitAnd:operator.and_,ast.BitXor:operator.xor,ast.LShift:operator.lshift,ast.RShift:operator.rshift,ast.Pow:operator.pow}
            if isinstance(node.op,ast.Pow) and (not isinstance(right,(int,float)) or abs(right)>64):
                raise ValueError("Exponent limit exceeded")
            if isinstance(node.op,(ast.LShift,ast.RShift)) and not 0<=right<=64: raise ValueError("Shift limit exceeded")
            if isinstance(node.op,ast.Mult) and isinstance(left,(str,list,tuple,bytes)) and len(left)*max(0,right)>100000: raise ValueError("Python value is too large")
            return ops[type(node.op)](left,right)
        if isinstance(node,ast.BoolOp):
            value=None
            for part in node.values:
                value=yield from self.evaluate(part)
                if isinstance(node.op,ast.And) and not value or isinstance(node.op,ast.Or) and value: break
            return value
        if isinstance(node,ast.Compare):
            left=yield from self.evaluate(node.left)
            ops={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.In:lambda a,b:a in b,ast.NotIn:lambda a,b:a not in b}
            for op,part in zip(node.ops,node.comparators):
                right=yield from self.evaluate(part)
                if not ops[type(op)](left,right): return False
                left=right
            return True
        if isinstance(node,ast.IfExp): return (yield from self.evaluate(node.body if (yield from self.evaluate(node.test)) else node.orelse))
        if isinstance(node,ast.JoinedStr):
            parts=[]
            for part in node.values:
                if isinstance(part,ast.FormattedValue):
                    value=yield from self.evaluate(part.value)
                    spec=(yield from self.evaluate(part.format_spec)) if part.format_spec else ""
                    if len(spec)>30 or any(int(n)>100000 for n in re.findall(r"\d+",spec)): raise ValueError("Format limit exceeded")
                    parts.append(format(value,spec))
                else: parts.append(part.value)
            return "".join(parts)
        if isinstance(node,ast.Call):
            function=yield from self.evaluate(node.func); args=[]; kwargs={}
            for arg in node.args: args.append((yield from self.evaluate(arg)))
            for arg in node.keywords:
                if arg.arg is None: raise ValueError("Expanded keyword arguments are unsupported")
                kwargs[arg.arg]=yield from self.evaluate(arg.value)
            return (yield from self.call(function,args,kwargs))
        raise ValueError(f"Unsupported Python expression at line {getattr(node,'lineno',0)}")

    def call(self,function,args,kwargs):
        self.budget()
        if isinstance(function,Function):
            if self.depth>=32: raise ValueError("Python call depth limit exceeded")
            params=function.node.args.args
            if len(args)>len(params): raise ValueError("Too many function arguments")
            if any(key not in {param.arg for param in params} for key in kwargs): raise ValueError("Unknown function keyword argument")
            local={param.arg:value for param,value in zip(params,args)}; local.update(kwargs)
            defaults=function.node.args.defaults
            for param,default in zip(params[len(params)-len(defaults):],defaults):
                if param.arg not in local: local[param.arg]=yield from self.evaluate(default)
            if any(param.arg not in local for param in params): raise ValueError("Missing function argument")
            old_env=self.env; self.env=function.globals; self.locals.append(local); self.global_names.append(set()); self.depth+=1
            try:
                yield from self.block(function.node.body)
            except Return as result: return result.value
            finally:
                self.depth-=1; self.locals.pop(); self.global_names.pop(); self.env=old_env
            return None
        if not isinstance(function,tuple): raise ValueError("Object is not callable")
        if function[0]=="math":
            return getattr(math,function[1])(*args,**kwargs)
        if function[0]=="method":
            base,name=function[1:]
            if base[0]=="api": function=("api",base[1]+"."+name)
            elif base[0]=="pin":
                pin=base[1]
                if name=="irq":
                    handler=kwargs.get("handler",args[0] if args else None)
                    trigger=kwargs.get("trigger",args[1] if len(args)>1 else "BOTH")
                    if handler is None:
                        self.edges.pop(pin,None)
                    else:
                        edge="BOTH" if trigger in {"BOTH",3} else "RISING" if trigger in {"IRQ_RISING",1} else "FALLING" if trigger in {"IRQ_FALLING",2} else None
                        if edge is None: raise ValueError("Invalid interrupt trigger")
                        self.edges[pin]={"edge":edge,"callbacks":[handler],"bounce":0,"last":-math.inf,"channel":base}
                        self.edge_levels[pin]=bool(self.inputs.get(pin,False))
                    return base
                if name in {"init","mode"}:
                    mode=args[0] if args else kwargs.get("mode","IN")
                    self.states[pin]=2 if mode=="IN" else int(bool(kwargs.get("value",0)))
                    return None
                if name in {"on","off","toggle"}: self.states[pin]=1 if name=="on" else 0 if name=="off" else 1-self.states.get(pin,0); return None
                if name=="value":
                    if args: self.states[pin]=int(bool(args[0])); return None
                    return int(self.inputs.get(pin,self.states.get(pin,0)==1))
            elif base[0]=="bus":
                if name in {"readfrom_mem","readfrom_mem_into"}:
                    if self.bus_read is None: raise ValueError("No circuit is connected to I2C")
                    address,register=int(args[0]),int(args[1])
                    count=int(args[2]) if name=="readfrom_mem" else len(args[2])
                    if not 0<=count<=256: raise ValueError("I2C read length must be 0..256")
                    data=bytes(self.bus_read(base[1],address,(register+i)&255) for i in range(count))
                    if name=="readfrom_mem_into":
                        args[2][:]=data
                        return None
                    return data
                if name=="writeto_mem":
                    if getattr(self,"bus_write_register",None) is None: raise ValueError("No circuit is connected to I2C")
                    address,register,data=int(args[0]),int(args[1]),bytes(args[2])
                    if len(data)>256: raise ValueError("I2C write length exceeds 256")
                    for i,value in enumerate(data):
                        self.bus_write_register(base[1],address,(register+i)&255,value)
                    return None
                if name in {"read_byte", "read_byte_data", "read_i2c_block_data"}:
                    if self.bus_read is None: raise ValueError("No circuit is connected to the I2C API")
                    address=int(args[0]); register=int(args[1]) if len(args)>1 else 0
                    count=int(args[2]) if name=="read_i2c_block_data" and len(args)>2 else (1 if name!="read_i2c_block_data" else 1)
                    if not 1<=count<=256: raise ValueError("I2C read length must be 1..256")
                    data=[self.bus_read(base[1],address,(register+i)&255) for i in range(count)]
                    return data if name=="read_i2c_block_data" else data[0]
                if name in {"write_byte","write_byte_data","write_i2c_block_data"}:
                    values=[args[1]] if name=="write_byte" else [args[1],*args[2]] if name=="write_i2c_block_data" else [args[1],args[2]]
                    for value in values: self.write_bus(base[1],args[0],int(value)&255)
                    return None
                if name=="close": return None
            elif base[0]=="lcd": return self.lcd_call(base[1],name,args,kwargs)
            elif base[0]=="spi":
                config=base[1]
                if name=="open":
                    if len(args)!=2: raise ValueError("SpiDev.open(bus, device) requires two arguments")
                    bus,device=int(args[0]),int(args[1])
                    if bus!=0 or device not in {0,1}: raise ValueError("Simulated Raspberry Pi SPI supports bus 0, CE0 or CE1")
                    config.update(bus=bus,device=device,opened=True); return None
                if name in {"xfer2","xfer"}:
                    if not config.get("opened"): raise ValueError("Call SpiDev.open(bus, device) before transfer")
                    if len(args)!=1 or not isinstance(args[0],(list,tuple)):
                        raise ValueError("SpiDev.xfer2 expects a list of bytes")
                    data=[int(value) for value in args[0]]
                    if not data or len(data)>256 or any(value<0 or value>255 for value in data):
                        raise ValueError("SPI transfer must contain 1..256 byte values")
                    if self.spi_transfer is None: raise ValueError("SPI is not connected to a simulated peripheral")
                    return self.spi_transfer(config["bus"],config["device"],data,int(config.get("mode",0)))
                if name=="close": config["opened"]=False; return None
                raise ValueError("Unsupported simulated spidev method: "+name)
            elif base[0]=="uart":
                config=base[1]
                if name=="write":
                    data=args[0].encode() if isinstance(args[0],str) else bytes(args[0])
                    if len(data)>4096: raise ValueError("UART write is limited to 4096 bytes")
                    if config.get("opened") and self.uart_write: self.uart_write(data)
                    return len(data)
                if name in {"read","readline"}:
                    limit=int(args[0]) if args else (4096 if name=="readline" else 1)
                    if not 0<=limit<=4096: raise ValueError("UART read length must be 0..4096")
                    buffer=config["rx"]
                    count=min(len(buffer),limit)
                    if name=="readline" and b"\n" in buffer[:count]: count=buffer[:count].index(b"\n")+1
                    data=bytes(buffer[:count]); del buffer[:count]
                    return data
                if name=="flush": return None
                if name=="close": config["opened"]=False; return None
                if name=="open": config["opened"]=True; return None
                raise ValueError("Unsupported simulated UART method: "+name)
            elif base[0]=="pwm":
                pin=base[1]
                if name in {"freq","duty_u16","duty_ns"}:
                    key="frequency" if name=="freq" else "duty"
                    if not args: return self.pwm[pin][key]
                    value=float(args[0])
                    if name=="freq":
                        if value<=0: raise ValueError("PWM frequency must be positive")
                    elif name=="duty_u16":
                        if not 0<=value<=65535: raise ValueError("PWM duty out of range")
                        value=value*100/65535
                    else:
                        value=value*self.pwm[pin]["frequency"]/10000000
                        if not 0<=value<=100: raise ValueError("PWM duty out of range")
                    self.pwm[pin][key]=value
                    self.states[pin]=int(self.pwm[pin]["duty"]>0)
                    return None
                if name=="deinit": self.pwm.pop(pin,None); self.states.pop(pin,None); return None
                if name in {"start","ChangeDutyCycle","ChangeFrequency"}:
                    if name=="ChangeFrequency":
                        frequency=float(args[0])
                        if not math.isfinite(frequency) or frequency<=0: raise ValueError("PWM frequency must be positive")
                        self.pwm[pin]['frequency']=frequency
                    else:
                        duty=float(args[0]) if args else 0.
                        if not math.isfinite(duty) or not 0<=duty<=100: raise ValueError("PWM duty cycle must be 0..100")
                        self.pwm[pin]['duty']=duty; self.states[pin]=int(duty>0)
                    return None
                if name=="stop": self.pwm[pin]['duty']=0.; self.states[pin]=0; return None
            if base[0]!="api": raise ValueError("Unsupported simulated device call: "+name)
        if function[0]=="string":
            if function[2] in {"ljust","rjust"} and args and args[0]>100000: raise ValueError("String limit exceeded")
            if function[2]=="format" and ("__" in function[1] or any(int(n)>100000 for n in re.findall(r"\d+",function[1]))): raise ValueError("Format limit exceeded")
            return getattr(function[1],function[2])(*args,**kwargs)
        name=function[1]; short=name.rsplit(".",1)[-1]
        if name.startswith("math.") and short in {"sin","cos","tan","sqrt","atan2","floor","ceil","fabs","radians","degrees","exp","log","isfinite"}:
            return getattr(math,short)(*args,**kwargs)
        if name == "input" or name in {"sys.stdin.readline", "sys.stdin.read"}:
            if name == "input" and args: self.serial=(self.serial+str(args[0]))[-65536:]
            self.waiting_input=True
            while not self.stdin: yield .01
            self.waiting_input=False
            value=self.stdin.pop(0)
            return value if name == "input" else value+"\n"
        if name in {"sys.stdout.write", "sys.stderr.write"}:
            text=str(args[0]); self.serial=(self.serial+text)[-65536:]; return len(text)
        if name in {"sys.stdout.flush", "sys.stderr.flush"}: return None
        if short in {"sleep","sleep_ms","sleep_us"}:
            delay=float(args[0])/({"sleep_ms":1000,"sleep_us":1000000}.get(short,1))
            if not math.isfinite(delay) or delay<=0: raise ValueError("sleep must be positive and finite")
            yield delay; return None
        if short in {"time","monotonic","ticks_ms"}: return self.time*(1000 if short=="ticks_ms" else 1)
        if short=="ticks_us": return int(self.time*1000000)
        if short=="ticks_diff": return int(args[0])-int(args[1])
        if short=="ticks_add": return int(args[0])+int(args[1])
        if short=="const": return args[0]
        if name in {"machine.PWM","PWM"}:
            pin=self.pin(args[0]); self.pwm[pin]={"frequency":float(kwargs.get("freq",1000)),"duty":0.0}
            self.states[pin]=0
            return ("pwm",pin)
        if short in {"Pin","LED","DigitalOutputDevice","DigitalInputDevice","Button"}:
            pin=self.pin(args[0] if args else kwargs["pin"])
            mode=args[1] if len(args)>1 else kwargs.get("mode","IN" if short in {"Button","DigitalInputDevice"} else "OUT")
            pull = kwargs.get("pull", args[2] if len(args)>2 else "")
            if short in {"Button", "DigitalInputDevice"}: pull = "PUD_UP" if kwargs.get("pull_up", True) else "PUD_DOWN"
            self.states[pin]=(3 if pull in {"PUD_UP", "PULL_UP"} else 4 if pull in {"PUD_DOWN", "PULL_DOWN"} else 2) if mode=="IN" else int(bool(kwargs.get("initial_value",0)))
            return ("pin",pin,short in {"Button", "DigitalInputDevice"} and kwargs.get("pull_up",True))
        if short=="setmode":
            if args[0] not in {"BCM","BOARD"}: raise ValueError("Invalid GPIO numbering mode")
            self.gpio_mode=args[0]; self.board_numbering=args[0]=="BOARD"; return None
        if short=="getmode": return self.gpio_mode
        if short=="gpio_function":
            state=self.states.get(self.pin(args[0]))
            return "OUT" if state in {0,1} else "IN" if state in {2,3,4} else "UNKNOWN"
        if short in {"add_event_detect","add_event_callback","remove_event_detect","event_detected","wait_for_edge"}:
            pin=self.pin(args[0])
            if short=="remove_event_detect":
                self.edges.pop(pin,None); self.edge_flags.discard(pin); return None
            if short=="event_detected":
                found=pin in self.edge_flags; self.edge_flags.discard(pin); return found
            if short=="add_event_callback":
                if pin not in self.edges: raise ValueError("Add event detection first")
                self.edges[pin]["callbacks"].append(args[1]); return None
            edge=args[1] if len(args)>1 else kwargs.get("edge")
            if edge not in {"RISING","FALLING","BOTH","IRQ_RISING","IRQ_FALLING"}: raise ValueError("Invalid GPIO edge")
            if short=="wait_for_edge":
                timeout=kwargs.get("timeout",args[2] if len(args)>2 else None)
                end=self.time+float(timeout)/1000 if timeout is not None else math.inf
                old=bool(self.inputs.get(pin,False))
                while self.time<end:
                    yield .001
                    now=bool(self.inputs.get(pin,False))
                    if self._edge_matches(edge,old,now): return args[0]
                    old=now
                return None
            if pin in self.edges: raise ValueError("Edge detection already enabled")
            callback=kwargs.get("callback",args[2] if len(args)>2 else None)
            bounce=kwargs.get("bouncetime",args[3] if len(args)>3 else 0) or 0
            self.edges[pin]={"edge":edge,"callbacks":[callback] if callback else [],
                             "bounce":max(0,float(bounce))/1000,"last":-math.inf,"channel":args[0]}
            self.edge_levels[pin]=bool(self.inputs.get(pin,False))
            return None
        if short=="setup":
            pull = kwargs.get("pull_up_down", args[2] if len(args)>2 else "")
            state = 3 if pull=="PUD_UP" else 4 if pull=="PUD_DOWN" else 2
            for value in (args[0] if isinstance(args[0],(list,tuple)) else [args[0]]): self.states[self.pin(value)]=state if args[1]=="IN" else int(kwargs.get("initial",0) not in {0,False,"LOW"})
            return None
        if short=="output":
            channels=args[0] if isinstance(args[0],(list,tuple)) else [args[0]]
            values=args[1] if isinstance(args[1],(list,tuple)) else [args[1]]*len(channels)
            if len(values)!=len(channels): raise ValueError("GPIO output channel and value counts differ")
            for channel,value in zip(channels,values):
                self.states[self.pin(channel)]=int(value not in {0,False,"LOW"})
            return None
        if short=="input":
            if len(args)!=1: raise ValueError("GPIO.input(pin) takes one argument; compare its result with GPIO.HIGH")
            return int(self.inputs.get(self.pin(args[0]),False))
        if short=="PWM":
            if len(args)<2: raise ValueError("GPIO.PWM requires a pin and frequency")
            pin=self.pin(args[0]); frequency=float(args[1])
            if self.states.get(pin)==2: raise ValueError("PWM pin must be configured as GPIO.OUT first")
            if not math.isfinite(frequency) or frequency<=0: raise ValueError("PWM frequency must be positive")
            self.pwm[pin]={'frequency':frequency,'duty':0.}; self.states[pin]=0
            return ("pwm",pin)
        if name in {"spidev.SpiDev","SpiDev"}:
            if not self.raspberry: raise ValueError("Simulated spidev is available on Raspberry Pi boards only")
            return ("spi",{"bus":None,"device":None,"opened":False,"mode":0,"max_speed_hz":500000})
        if short=="cleanup":
            pins=args[0] if args and isinstance(args[0],(list,tuple)) else [args[0]] if args else list(self.states)
            for value in pins:
                pin=value if value in self.states else self.pin(value)
                self.states.pop(pin,None); self.edges.pop(pin,None); self.edge_flags.discard(pin)
            if not args: self.gpio_mode=None
            return None
        if short=="setwarnings": return None
        if short in {"SMBus","I2C","SoftI2C"}: return ("bus",int(args[0] if args else kwargs.get("id",1)))
        if name=="serial.Serial" or short=="Serial":
            baud=int(kwargs.get("baudrate",args[1] if len(args)>1 else 9600))
            if not 1<=baud<=4000000: raise ValueError("UART baud rate must be 1..4000000")
            config={"port":str(args[0] if args else kwargs.get("port","")),"baudrate":baud,
                    "opened":bool(kwargs.get("timeout",None) is not False),"rx":bytearray()}
            self.uart_objects.append(config)
            return ("uart",config)
        if short=="CharLCD":
            if kwargs.get("i2c_expander",args[0] if args else "PCF8574")!="PCF8574": raise ValueError("Only PCF8574 LCD backpacks are supported")
            address=int(kwargs.get("address",args[1] if len(args)>1 else 0x27)); bus=int(kwargs.get("port",1))
            if kwargs.get("cols",16)!=16 or kwargs.get("rows",2)!=2: raise ValueError("LCD model supports 16x2 only")
            self.lcds[address]={"bus":bus,"cursor_pos":(0,0),"backlight_enabled":bool(kwargs.get("backlight_enabled",True))}
            self.write_nibble(address,3); self.write_nibble(address,3); self.write_nibble(address,2)
            for value in (0x28,0x0c,1,6): self.write_lcd(address,value)
            return ("lcd",address)
        if name=="print":
            self.serial=(self.serial+str(kwargs.get("sep"," ")).join(map(str,args))+str(kwargs.get("end","\n")))[-65536:]
            return None
        builtins={"range":range,"len":len,"str":str,"int":int,"float":float,"bool":bool,"chr":chr,"ord":ord,"hex":hex,"bin":bin,"abs":abs,"min":min,"max":max,"round":round,"list":list,"tuple":tuple,"bytes":bytes,"bytearray":bytearray,"enumerate":lambda x:list(enumerate(x)),"zip":lambda *x:list(zip(*x))}
        if name in builtins:
            if name in {"bytes","bytearray"} and args and isinstance(args[0],int) and args[0]>100000: raise ValueError("Bytes limit exceeded")
            value=builtins[name](*args,**kwargs)
            if hasattr(value,"__len__") and len(value)>100000: raise ValueError("Python collection limit exceeded")
            return value
        raise ValueError("Unsupported simulated Python API: "+name)

    def write_bus(self,bus,address,value):
        if self.bus_write is None: raise ValueError("No circuit is connected to the I2C API")
        self.bus_write(bus,address,value)

    def receive_uart(self,data):
        for config in self.uart_objects:
            if config["opened"] and len(config["rx"])<65536:
                config["rx"].extend(data[:65536-len(config["rx"])])

    def write_nibble(self,address,nibble,rs=0):
        info=self.lcds[address]; value=(nibble<<4)|rs|(8 if info["backlight_enabled"] else 0)
        self.write_bus(info["bus"],address,value|4); self.write_bus(info["bus"],address,value)

    def write_lcd(self,address,value,rs=0):
        self.write_nibble(address,value>>4,rs); self.write_nibble(address,value&15,rs)

    def lcd_call(self,address,name,args,kwargs):
        info=self.lcds[address]
        if name in {"clear","home"}: self.write_lcd(address,1 if name=="clear" else 2); info["cursor_pos"]=(0,0)
        elif name=="write_string":
            from unicodedata import normalize
            row,col=info["cursor_pos"]
            for character in normalize("NFC",str(args[0])):
                if character=="\n": row=(row+1)%2; continue
                if character=="\r": col=0; continue
                self.write_lcd(address,0x80|(row*0x40+col))
                for byte in character.encode("utf-8"): self.write_lcd(address,byte,1)
                col+=1
                if col==16: col=0; row=(row+1)%2
            info["cursor_pos"]=(row,col)
        elif name=="close":
            if kwargs.get("clear",False): self.write_lcd(address,1)
        else: raise ValueError("Unsupported LCD method: "+name)

    def import_module(self,name):
        known={"time","utime","machine","micropython","gpiozero","RPi","RPi.GPIO","electroschem","smbus","smbus2","RPLCD.i2c","sys","spidev","serial","math"}
        if name in known: return ("api",name)
        if name in self.modules: return self.modules[name]
        if name=="hardware" and (self.root is None or not (self.root/(name+".py")).is_file()):
            raise ValueError("The 'hardware' third-party module is not available in this simulator. Use machine, gpiozero, RPi.GPIO, smbus/smbus2 or spidev, or add a local hardware.py helper that uses these simulated APIs.")
        if self.root is None or not name.isidentifier() or name.startswith("_") or len(self.modules)>=16:
            raise ValueError("Unsupported Python import: "+name)
        path=(self.root/(name+".py")).resolve()
        if path.parent!=self.root or not path.is_file() or path.stat().st_size>100000:
            raise ValueError("Only local Python helper modules and simulated hardware APIs can be imported: "+name)
        namespace={}; self.modules[name]=namespace; old=self.env; old_locals=self.locals; old_globals=self.global_names
        self.env=namespace; self.locals=[]; self.global_names=[]
        try: yield from self.block(ast.parse(path.read_text(encoding="utf-8-sig")).body)
        finally: self.env=old; self.locals=old_locals; self.global_names=old_globals
        return namespace

    def block(self,statements):
        for node in statements:
            self.budget()
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                for alias in node.names:
                    module=yield from self.import_module(alias.name if isinstance(node,ast.Import) else node.module)
                    value=module if isinstance(node,ast.Import) else module[alias.name] if isinstance(module,dict) else ("api",module[1]+"."+alias.name)
                    if isinstance(node,ast.Import) and "." in alias.name and not alias.asname:
                        root=alias.name.split(".")[0]
                        self.assign(ast.Name(id=root,ctx=ast.Store()),{"GPIO":module} if root=="RPi" else {alias.name.split(".")[1]:module})
                    else:
                        self.assign(ast.Name(id=alias.asname or alias.name,ctx=ast.Store()),value)
            elif isinstance(node,ast.FunctionDef):
                if node.decorator_list or node.args.vararg or node.args.kwarg or node.args.kwonlyargs or node.args.posonlyargs:
                    raise ValueError("Function decorators and expanded/keyword-only arguments are not supported")
                self.assign(ast.Name(id=node.name,ctx=ast.Store()),Function(node,self.env))
            elif isinstance(node,ast.Assign):
                value=yield from self.evaluate(node.value)
                for target in node.targets:
                    if isinstance(target,ast.Attribute):
                        obj=yield from self.evaluate(target.value)
                        if isinstance(obj,tuple) and obj[0]=="lcd" and target.attr in {"cursor_pos","backlight_enabled"}:
                            self.lcds[obj[1]][target.attr]=value
                            if target.attr=="cursor_pos": self.write_lcd(obj[1],0x80|(int(value[0])*0x40+int(value[1])))
                            else: self.write_bus(self.lcds[obj[1]]["bus"],obj[1],8 if value else 0)
                        elif isinstance(obj,tuple) and obj[0]=="spi" and target.attr in {"max_speed_hz","mode","bits_per_word","lsbfirst","no_cs"}:
                            if target.attr in {"mode","bits_per_word"} and int(value)<0: raise ValueError("Invalid SPI configuration")
                            obj[1][target.attr]=value
                        else: raise ValueError("Unsupported device property assignment")
                    else: self.assign(target,value)
            elif isinstance(node,ast.AugAssign):
                value=yield from self.evaluate(ast.BinOp(left=node.target,op=node.op,right=node.value)); self.assign(node.target,value)
            elif isinstance(node,ast.Expr): yield from self.evaluate(node.value)
            elif isinstance(node,ast.If): yield from self.block(node.body if (yield from self.evaluate(node.test)) else node.orelse)
            elif isinstance(node,ast.While):
                while (yield from self.evaluate(node.test)):
                    self.budget()
                    try: yield from self.block(node.body)
                    except Continue: pass
                    except Break: break
                    # Yield a simulation millisecond for tight polling loops.
                    # Sleep remains recommended for realistic timing, but an
                    # input-driven loop must not consume the instruction budget.
                    yield .001
                else: yield from self.block(node.orelse)
            elif isinstance(node,ast.For):
                values=yield from self.evaluate(node.iter)
                for value in values:
                    self.budget(); self.assign(node.target,value)
                    try: yield from self.block(node.body)
                    except Continue: continue
                    except Break: break
                else: yield from self.block(node.orelse)
            elif isinstance(node,ast.Return): raise Return((yield from self.evaluate(node.value)) if node.value else None)
            elif isinstance(node,ast.Break): raise Break()
            elif isinstance(node,ast.Continue): raise Continue()
            elif isinstance(node,ast.Global):
                if self.global_names: self.global_names[-1].update(node.names)
            elif isinstance(node,ast.Pass): pass
            else: raise ValueError("Unsupported Python statement: "+type(node).__name__)

    @staticmethod
    def _edge_matches(edge,old,new):
        return old!=new and (edge=="BOTH" or new and edge in {"RISING","IRQ_RISING"} or not new and edge in {"FALLING","IRQ_FALLING"})

    def _dispatch_edges(self,target):
        for pin,config in list(self.edges.items()):
            now=bool(self.inputs.get(pin,False)); old=self.edge_levels.get(pin,now)
            self.edge_levels[pin]=now
            if self._edge_matches(config["edge"],old,now) and target-config["last"]>=config["bounce"]:
                config["last"]=target; self.edge_flags.add(pin)
                for callback in list(config["callbacks"]):
                    self.edge_tasks.append([target,self.call(callback,[config["channel"]],{})])
        remaining=[]
        for wake,task in self.edge_tasks:
            if wake<=target:
                try: wake+=next(task)
                except StopIteration: continue
            remaining.append([wake,task])
        self.edge_tasks=remaining

    def advance(self,dt,inputs=None):
        target=self.time+dt; self.inputs=inputs or {}; self.steps=0
        self._dispatch_edges(target)
        while self.wake<=target:
            self.time=self.wake
            try: self.wake+=next(self.program)
            except StopIteration: self.wake=math.inf; break
        self.time=target
        return dict(self.states)

    def submit_input(self, text):
        if len(self.stdin)>=100: raise ValueError("Simulated input queue is full")
        self.stdin.append(str(text)[:4096])
