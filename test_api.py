import os
from logging.config import dictConfig
import logging

# Assume BASE_DIR is defined somewhere, e.g., for a Django project
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': os.path.join(BASE_DIR, 'video_processing.log'),
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
        },
    },
    'loggers': {
        'video_processor': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': True,
        },
    },
}

# Apply the logging configuration
dictConfig(LOGGING)

# Get a reference to your custom logger
video_logger = logging.getLogger('video_processor')

# Now, when you log messages, they will follow your configuration
video_logger.info("Starting the video processing pipeline...")
video_logger.debug("This message won't be displayed because the level is INFO.")
video_logger.error("An error occurred during video conversion!")

print(os.path.abspath(__file__))
print(__file__)