import os
from functools import lru_cache

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

COLLECTION_NAME = "articles"


@lru_cache(maxsize=1)
def get_client():
    url = os.environ.get("MONGODB_URL")
    if not url:
        raise ValueError("MONGODB_URL is not set in environment")
    return MongoClient(url)


def get_database():
    db_name = os.environ.get("MONGODB_NAME", "Dtagent")
    return get_client()[db_name]


def get_articles_collection():
    collection = get_database()[COLLECTION_NAME]
    collection.create_index([("source", 1), ("url", 1)], unique=True)
    return collection


def find_article(url):
    collection = get_articles_collection()
    return collection.find_one({"url": url})


def create_article(document):
    collection = get_articles_collection()
    return collection.insert_one(document)