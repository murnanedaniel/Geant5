// Apply the same Geant5 acceptance check to the file before allocating a
// GPU. The loaded plugin still has to pass the in-process field guard.
#include "Geant5FusedScan.h"
#include <elf.h>
#include <cstring>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

int main(int argc,char** argv) {
  if (argc!=2) return 2;
  std::ifstream input(argv[1],std::ios::binary);
  input.exceptions(std::ios::badbit|std::ios::failbit);
  Elf64_Ehdr header{};
  input.read(reinterpret_cast<char*>(&header),sizeof header);
  if (std::memcmp(header.e_ident,ELFMAG,SELFMAG) ||
      header.e_ident[EI_CLASS]!=ELFCLASS64 || header.e_ident[EI_DATA]!=ELFDATA2LSB ||
      header.e_type!=ET_DYN || header.e_machine!=EM_X86_64 ||
      header.e_phentsize!=sizeof(Elf64_Phdr) || !header.e_phnum) return 2;
  std::vector<Elf64_Phdr> segments(header.e_phnum);
  input.seekg(header.e_phoff);
  input.read(reinterpret_cast<char*>(segments.data()),sizeof(Elf64_Phdr)*segments.size());
  long found=0;
  std::size_t size=0;
  for (const auto& entry:segments) {
    if (entry.p_type!=PT_LOAD || (entry.p_flags&(PF_R|PF_X))!=(PF_R|PF_X)) continue;
    if (!entry.p_filesz || entry.p_filesz>entry.p_memsz || entry.p_memsz>(1ull<<28)) return 2;
    std::vector<unsigned char> bytes(entry.p_memsz);
    input.seekg(entry.p_offset);
    input.read(reinterpret_cast<char*>(bytes.data()),entry.p_filesz);
    size+=bytes.size();
    found+=fused(bytes.data(),bytes.size());
  }
  if (!size) return 2;
  std::cout<<found<<" "<<size<<"\n";
}
