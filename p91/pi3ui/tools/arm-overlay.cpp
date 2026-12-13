#undef NDEBUG
#define main pi_main
#include "../main.cpp"
#undef main
#include <assert.h>
bool catchField(bool,const char*){assert(false);return false;}
static bool mock(const char*){return true;}
int main(int argc,char**argv){
 assert(argc==2);
 using namespace assist;
 aiui::sendHook=mock;
 auto grab=[&](const char*name){
   m.now+=5000;assist::poll(m.now);
   press::start();render();press::paint();assist::draw();
   assert(ppm(argv[1],name));
 };
 m.page=DISPLAY;m.bright=85;grab("01-display");
 assist::start();grab("02-choices");
 act(Item0+3);agree();assert(ui.phase==Preview);grab("03-edit");
 agree();assert(ui.phase==Changed&&m.bright==70);grab("04-undo");act(Exit);assert(m.bright==85);stop();
 m.page=CAMERA;field.camera.choose(0);field.camera.begin(CameraForm::Address);field.camera.key(33);assist::start();act(Item0+3);agree();assert(ui.phase==Preview);
 grab("07-camera");agree();assert(!strcmp(field.camera.draft,"192.168.1.64"));act(Exit);assert(!*field.camera.draft);stop();
 puts("PASS simulated touch choices, presentation, approved brightness/IP edits and undo");
}
