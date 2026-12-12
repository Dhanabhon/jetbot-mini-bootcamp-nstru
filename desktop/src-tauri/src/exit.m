#import <AppKit/AppKit.h>
#import <objc/runtime.h>

// AppKit's Quit and Dock commands call the application delegate directly.
// Tao's delegate does not implement this optional method. Keep its other methods intact.
static bool (*shouldExit)(void);
static NSApplicationTerminateReply studioShouldTerminate(id self, SEL cmd, NSApplication *sender) {
    (void)self; (void)cmd; (void)sender;
    return shouldExit() ? NSTerminateNow : NSTerminateCancel;
}

bool studio_install_exit(bool (*callback)(void)) {
    id delegate = NSApp.delegate;
    if (!delegate) return false;
    shouldExit = callback;
    return class_addMethod([delegate class], @selector(applicationShouldTerminate:),
                           (IMP)studioShouldTerminate, "Q@:@");
}
