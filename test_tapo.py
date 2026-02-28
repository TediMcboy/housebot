"""
Quick test: can we connect to the Tapo C210 and pull a frame?

Usage:
    python test_tapo.py <ip> <username> <password>
    python test_tapo.py 192.168.0.248 tedrosmccoy yourpassword

Saves a snapshot to tapo_test.jpg if successful.
"""

import sys
import asyncio


async def test(ip: str, username: str, password: str):
    print(f"\nConnecting to Tapo camera at {ip}...")
    print(f"Username: {username}")

    try:
        from pytapo import Tapo
    except ImportError as e:
        print(f"ERROR: pytapo import failed: {e}")
        print("Run: pip install pytapo")
        return False
    except Exception as e:
        print(f"ERROR: unexpected import error: {type(e).__name__}: {e}")
        return False

    try:
        cam = Tapo(ip, username, password)
        print("  Auth OK - connected to camera")
    except Exception as e:
        print(f"  AUTH FAILED: {e}")
        print("\n  Check: username/password correct? Camera on same network?")
        return False

    # Pull device info
    try:
        info = cam.getBasicInfo()
        print(f"  Device info: {info}")
    except Exception as e:
        print(f"  Could not get device info: {e}")

    # Try to grab a snapshot
    print("\nAttempting to pull a snapshot...")
    try:
        jpg = cam.getSnapshot()
        if jpg and len(jpg) > 0:
            with open("tapo_test.jpg", "wb") as f:
                f.write(jpg)
            print(f"  SUCCESS - saved tapo_test.jpg ({len(jpg)} bytes)")
            print("\nCamera works. pytapo integration is viable.")
            return True
        else:
            print("  Snapshot returned empty data")
            return False
    except Exception as e:
        print(f"  Snapshot failed: {e}")

    # Try streaming frames
    print("\nAttempting frame stream...")
    try:
        stream = cam.getVideoFeed()
        frame = next(stream)
        if frame:
            with open("tapo_test_frame.jpg", "wb") as f:
                f.write(frame)
            print(f"  SUCCESS - saved tapo_test_frame.jpg ({len(frame)} bytes)")
            return True
    except Exception as e:
        print(f"  Stream failed: {e}")

    return False


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        print("Example: python test_tapo.py 192.168.0.248 tedrosmccoy yourpassword")
        sys.exit(1)

    ip, user, pw = sys.argv[1], sys.argv[2], sys.argv[3]
    result = asyncio.run(test(ip, user, pw)) if sys.version_info >= (3, 7) else test(ip, user, pw)
    sys.exit(0 if result else 1)
