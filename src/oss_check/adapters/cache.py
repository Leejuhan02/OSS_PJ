from collections import OrderedDict
from datetime import datetime, timedelta
from functools import wraps


DEFAULT_MAXSIZE = 256


def cache_24_hours(func=None, *, maxsize: int = DEFAULT_MAXSIZE):
    if maxsize <= 0:
        raise ValueError("maxsize must be positive")

    def decorator(target_func):
        # 클로저: 이 데코레이터를 통과하는 함수들만 접근할 수 있는 독립된 캐시 저장소
        cache: OrderedDict[str, tuple[object, datetime]] = OrderedDict()

        @wraps(target_func)
        def wrapper(*args, **kwargs):
            # fetch(self, package_name)에서 패키지 이름 추출
            package_name = args[1] if len(args) > 1 else kwargs.get("package_name")

            now = datetime.now()
            # 캐시가 있고 24시간이 지나지 않았다면 네트워크 통신 없이 반환
            if package_name in cache:
                cached_data, timestamp = cache[package_name]
                if now - timestamp < timedelta(hours=24):
                    cache.move_to_end(package_name)
                    return cached_data
                del cache[package_name]

            # 캐시에 없으면 원래 함수(fetch)를 실행하여 통신 진행
            result = target_func(*args, **kwargs)

            # 정상적인 결괏값만 현재 시간과 함께 캐시에 저장하고 상한을 유지
            if result is not None:
                if package_name in cache:
                    cache[package_name] = (result, now)
                    cache.move_to_end(package_name)
                else:
                    while len(cache) >= maxsize:
                        cache.popitem(last=False)
                    cache[package_name] = (result, now)

            return result

        # 테스트 파일에서 언제든 캐시를 비울 수 있도록 함수에 clear 통로를 열어둠
        wrapper.cache_clear = cache.clear
        return wrapper

    if func is not None:
        return decorator(func)
    return decorator