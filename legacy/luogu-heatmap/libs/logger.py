import logging

# 此处修改颜色
FMTDCIT: dict[str, str] = {
    'ERROR'   : "\033[31mERROR\033[0m",
    'INFO'    : "\033[37mINFO\033[0m",
    'DEBUG'   : "\033[1mDEBUG\033[0m",
    'WARN'    : "\033[33mWARN\033[0m",
    'WARNING' : "\033[33mWARNING\033[0m",
    'CRITICAL': "\033[35mCRITICAL\033[0m",
}

class Filter(logging.Filter):
    '''修改提示颜色'''
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)

    def filter(self, record: logging.LogRecord) -> bool:
        record.levelname = FMTDCIT[record.levelname]
        return True

my_filter = Filter()
formatter = logging.Formatter(
    fmt = "%(asctime)s <%(filename)s,line %(lineno)s> [%(levelname)s]: %(message)s",
    datefmt = "%y/%m/%d %H:%M:%S"
)

logger = logging.getLogger("HfIS_logger")
logger.setLevel(logging.DEBUG)

my_handler = logging.StreamHandler()
my_handler.setFormatter(formatter)
my_handler.addFilter(my_filter)

file_handler = logging.FileHandler('main.log', encoding="utf-8")
file_handler.setLevel(level=logging.INFO)
file_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(my_handler)
